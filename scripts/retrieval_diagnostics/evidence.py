import json
import unicodedata
from copy import deepcopy
from dataclasses import dataclass
from typing import Protocol

from causal_eval.pilot.config import PROMPTS
from causal_eval.pilot.data import tokens
from causal_eval.pilot.tokenizer import encoding


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@dataclass(frozen=True)
class PublicQuestion:
    id: str
    question: str


@dataclass(frozen=True)
class SupportLocator:
    titles: tuple[str, ...]
    sentence_ids: tuple[int, ...]


def public(q):
    return PublicQuestion(q["id"], q["question"])


def locator(q):
    return SupportLocator(
        tuple(q["supporting_facts"]["title"]), tuple(q["supporting_facts"]["sent_id"])
    )


def oracle_docs(loc: SupportLocator, context: dict):
    """No answer argument: only annotated locations and public source sentences."""
    lookup = dict(zip(context["title"], context["sentences"], strict=True))
    result = []
    for i, (title, index) in enumerate(zip(loc.titles, loc.sentence_ids, strict=True)):
        if title not in lookup or not 0 <= index < len(lookup[title]):
            raise ValueError("Invalid support location")
        result.append(
            {"id": f"oracle-{i}", "title": title, "text": title + "\n" + lookup[title][index]}
        )
    return result


class Reranker(Protocol):
    def rank(
        self, question: PublicQuestion, query: str, docs: list[dict], k: int
    ) -> list[dict]: ...


class LexicalDiversityReranker:
    """Label-free greedy lexical coverage, with an explicit redundancy penalty."""

    def rank(self, question, query, docs, k=3):
        q = set(tokens(query))
        original = set(tokens(question.question))
        selected = []
        pool = {d["id"]: deepcopy(d) for d in docs}

        def coverage(a, b):
            return len(a & b) / max(1, len(a))

        while pool and len(selected) < k:

            def score(d):
                words = set(tokens(d["text"]))
                title = set(tokens(d["title"]))
                redundant = max(
                    (
                        len(words & set(tokens(s["text"])))
                        / max(1, len(words | set(tokens(s["text"]))))
                        for s in selected
                    ),
                    default=0,
                )
                return (
                    0.6 * coverage(q, words)
                    + 0.3 * coverage(original, words)
                    + 0.1 * coverage(q, title)
                    - 0.15 * redundant
                )

            item = min(pool.values(), key=lambda d: (-score(d), d["id"]))
            selected.append({**item, "rerank_score": score(item)})
            del pool[item["id"]]
        return selected


def serialize_docs(docs):
    return json.dumps(docs, ensure_ascii=False, sort_keys=True)


def answer_messages(history, docs):
    return deepcopy(history) + [
        {"role": "user", "content": PROMPTS["answer"] + "\nFinal evidence: " + serialize_docs(docs)}
    ]


def input_tokens(messages):
    return (
        sum(len(encoding().encode(m["content"], disallowed_special=())) + 16 for m in messages) + 32
    )


def pack(history, docs, total_limit=6000, evidence_limit=1400, document_limit=320):
    """Same deterministic order/ID-dedup/prefix truncation for all budget conditions."""
    enc = encoding()
    selected = []
    seen = set()
    events = []
    if input_tokens(answer_messages(history, [])) > total_limit:
        raise ValueError("Unmodified history exceeds input budget")
    for doc in docs:
        if doc["id"] in seen:
            continue
        seen.add(doc["id"])
        text_ids = enc.encode(doc["text"], disallowed_special=())[:document_limit]

        def candidate(n, doc=doc, text_ids=text_ids):
            return {"id": doc["id"], "title": doc["title"], "text": enc.decode(text_ids[:n])}

        def fits(n):
            candidate_docs = selected + [candidate(n)]
            return (
                len(enc.encode(serialize_docs(candidate_docs), disallowed_special=()))
                <= evidence_limit
                and input_tokens(answer_messages(history, candidate_docs)) <= total_limit
            )

        if not fits(0):
            events.append({"id": doc["id"], "reason": "metadata_does_not_fit"})
            continue
        lo, hi = 0, len(text_ids)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(mid):
                lo = mid
            else:
                hi = mid - 1
        # BPE boundary effects can be nonmonotone; the actual final check is authoritative.
        while lo > 0 and not fits(lo):
            lo -= 1
        if not fits(lo):
            raise ValueError("Packer budget check failed")
        selected.append(candidate(lo))
        events.append(
            {
                "id": doc["id"],
                "original_text_tokens": len(enc.encode(doc["text"], disallowed_special=())),
                "retained_text_tokens": lo,
                "reason": "truncated" if lo < len(text_ids) else "retained",
            }
        )
    messages = answer_messages(history, selected)
    assert input_tokens(messages) <= total_limit
    assert len(enc.encode(serialize_docs(selected), disallowed_special=())) <= evidence_limit
    return selected, {
        "events": events,
        "input_token_estimate": input_tokens(messages),
        "evidence_tokens": len(enc.encode(serialize_docs(selected), disallowed_special=())),
        "total_limit": total_limit,
        "evidence_limit": evidence_limit,
    }


def support_audit(q, docs, corpus_by_id):
    facts = []
    context = dict(zip(q["context"]["title"], q["context"]["sentences"], strict=True))
    for title, index in zip(
        q["supporting_facts"]["title"], q["supporting_facts"]["sent_id"], strict=True
    ):
        sentence = context[title][index]
        matches = [d for d in docs if d["title"] == title]
        visible = any(canonical(sentence) in canonical(d["text"]) for d in matches)
        source_present = any(
            canonical(sentence) in canonical(" ".join(corpus_by_id[d["id"]]["sentences"]))
            for d in matches
            if d["id"] in corpus_by_id
        )
        facts.append(
            {
                "title": title,
                "sentence_id": index,
                "sentence": sentence,
                "title_hit": bool(matches),
                "sentence_visible": visible,
                "loss": "visible"
                if visible
                else "truncated_or_packed"
                if source_present
                else "title_variant_or_source_mismatch"
                if matches
                else "not_retrieved",
            }
        )
    return {
        "facts": facts,
        "document_recall": len({f["title"] for f in facts if f["title_hit"]})
        / max(1, len({f["title"] for f in facts})),
        "sentence_recall": sum(f["sentence_visible"] for f in facts) / max(1, len(facts)),
        "all_titles": all(f["title_hit"] for f in facts),
        "all_sentences": all(f["sentence_visible"] for f in facts),
        "definition": "Exact whitespace/NFKC/case-normalized complete annotated sentence in supplied evidence fields; not semantic sufficiency.",
    }


def without_read_notes(history):
    """Surgically remove the top-level notes member, without reserializing query."""
    result = deepcopy(history)
    if (
        len(result) < 2
        or result[-1]["role"] != "assistant"
        or result[-2]["role"] != "user"
        or not result[-2]["content"].startswith(PROMPTS["read"])
    ):
        raise ValueError("Expected fixed-workflow final read response")
    raw = result[-1]["content"]
    original = json.loads(raw)
    if not isinstance(original, dict) or "notes" not in original or "query" not in original:
        raise ValueError("Missing read notes/query JSON")
    decoder = json.JSONDecoder()
    pos = raw.index("{") + 1
    members = []
    while True:
        start = pos
        while raw[pos].isspace():
            pos += 1
        if raw[pos] == "}":
            break
        key, end = decoder.raw_decode(raw, pos)
        pos = end
        while raw[pos].isspace():
            pos += 1
        if raw[pos] != ":":
            raise ValueError("Expected JSON member colon")
        pos += 1
        while raw[pos].isspace():
            pos += 1
        _, end = decoder.raw_decode(raw, pos)
        pos = end
        while raw[pos].isspace():
            pos += 1
        comma = pos if raw[pos] == "," else None
        members.append((key, start, end, comma))
        if comma is None:
            break
        pos = comma + 1
    if len({m[0] for m in members}) != len(members):
        raise ValueError("Duplicate read-response keys")
    index = next(i for i, m in enumerate(members) if m[0] == "notes")
    _, start, end, comma = members[index]
    if comma is not None:
        edited = raw[:start] + raw[comma + 1 :]
    else:
        previous_comma = members[index - 1][3]
        edited = raw[:previous_comma] + raw[end:]
    result[-1]["content"] = edited
    assert result[:-1] == history[:-1]
    assert json.loads(edited) == {k: v for k, v in original.items() if k != "notes"}
    return result
