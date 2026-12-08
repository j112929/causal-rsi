import json
import math
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from causal_eval.pilot.config import PilotConfig, digest


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def prepare(config: PilotConfig, destination: Path, source: Path | None = None) -> dict:
    import pyarrow.parquet as pq

    destination.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/{config.dataset_revision}/distractor/validation-00000-of-00001.parquet"
    if source is None:
        source = destination / "source.parquet"
        if not source.exists():
            with urlopen(url, timeout=120) as response:
                source.write_bytes(response.read())
    if sha256(source.read_bytes()).hexdigest() != config.dataset_sha256:
        raise ValueError("Pinned source file SHA256 mismatch")
    rows = pq.read_table(source).to_pylist()
    # Stable SHA ranking independent of source row order or Python RNG implementation.
    rows.sort(key=lambda row: sha256(f"{config.seed}:{row['id']}".encode()).hexdigest())
    selected = rows[: config.questions]
    if len(selected) != config.questions or len({r["id"] for r in selected}) != config.questions:
        raise ValueError("Need 50 distinct public questions")
    documents: dict[str, dict] = {}
    for row in selected:
        context = row["context"]
        for title, sentences in zip(context["title"], context["sentences"], strict=True):
            doc = {"title": title, "sentences": sentences}
            documents[digest(doc)] = doc
    corpus = [{"id": key, **documents[key]} for key in sorted(documents)]
    index = build_index(corpus)
    files = {"questions.json": selected, "corpus.json": corpus, "index.json": index}
    for name, value in files.items():
        (destination / name).write_text(json.dumps(value, ensure_ascii=False, sort_keys=True))
    manifest = {
        "dataset": "hotpotqa/hotpot_qa",
        "revision": config.dataset_revision,
        "source_url": url,
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "dataset_card": f"https://huggingface.co/datasets/hotpotqa/hotpot_qa/blob/{config.dataset_revision}/README.md",
        "license": "CC-BY-SA-4.0",
        "attribution": "HotpotQA (Yang et al., 2018), Wikipedia contributors",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "selection": "first 50 by ascending SHA256(decimal seed + ':' + question ID), no outcome filtering",
        "seed": config.seed,
        "question_ids": [r["id"] for r in selected],
        "recovery_ids": [r["id"] for r in selected[:10]],
        "smoke_ids": [r["id"] for r in selected[:2]],
        "documents": len(corpus),
        "corpus_scope": "pooled distractor contexts of all 50 selected questions; not full Wikipedia",
        "gold_access": "answers/supporting facts used only by scorer, never passed to model or ranker",
        "files": {name: sha256((destination / name).read_bytes()).hexdigest() for name in files},
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def build_index(corpus: list[dict]) -> dict:
    lengths = []
    postings: dict[str, dict[str, int]] = {}
    for i, doc in enumerate(corpus):
        counts = Counter(tokens(doc["title"] + " " + " ".join(doc["sentences"])))
        lengths.append(sum(counts.values()))
        for word, count in counts.items():
            postings.setdefault(word, {})[str(i)] = count
    return {
        "version": "bm25-v1",
        "k1": 1.5,
        "b": 0.75,
        "lengths": lengths,
        "postings": postings,
        "corpus_hash": digest(corpus),
    }


class LocalRetriever:
    def __init__(self, corpus: list[dict], index: dict, document_tokens: int = 320):
        from causal_eval.pilot.tokenizer import encoding

        if index["corpus_hash"] != digest(corpus):
            raise ValueError("Index/corpus mismatch")
        self.corpus, self.index, self.limit = corpus, index, document_tokens
        self.encoding = encoding()

    def search(self, query: str, k: int) -> list[dict]:
        n = len(self.corpus)
        lengths = self.index["lengths"]
        average = sum(lengths) / max(n, 1)
        scores = [0.0] * n
        for word in sorted(set(tokens(query))):
            posting = self.index["postings"].get(word, {})
            idf = math.log(1 + (n - len(posting) + 0.5) / (len(posting) + 0.5))
            for key, tf in posting.items():
                i = int(key)
                scores[i] += (
                    idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * lengths[i] / max(average, 1)))
                )
        order = sorted(range(n), key=lambda i: (-scores[i], self.corpus[i]["id"]))[:k]
        result = []
        for i in order:
            doc = self.corpus[i]
            text = doc["title"] + "\n" + " ".join(doc["sentences"])
            result.append(
                {
                    "id": doc["id"],
                    "title": doc["title"],
                    "score": scores[i],
                    "text": self.encoding.decode(
                        self.encoding.encode(text, disallowed_special=())[: self.limit]
                    ),
                }
            )
        return result


def load_data(directory: Path) -> tuple[list[dict], LocalRetriever, dict]:
    manifest = json.loads((directory / "manifest.json").read_text())
    for filename, expected in manifest["files"].items():
        if sha256((directory / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Dataset integrity failed: {filename}")
    questions = json.loads((directory / "questions.json").read_text())
    corpus = json.loads((directory / "corpus.json").read_text())
    index = json.loads((directory / "index.json").read_text())
    return questions, LocalRetriever(corpus, index), manifest


def normalize(text: str) -> str:
    import string

    text = "".join(ch for ch in text.lower() if ch not in string.punctuation)
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", text).split())


def score(raw: str, gold: str) -> dict[str, Any]:
    try:
        answer = json.loads(raw)["answer"]
        if not isinstance(answer, str):
            raise TypeError("answer must be string")
        valid = True
    except (ValueError, KeyError, TypeError):
        answer, valid = "", False
    return {
        "raw_answer": raw,
        "parsed_answer": answer,
        "gold": gold,
        "normalized_answer": normalize(answer),
        "normalized_gold": normalize(gold),
        "format_valid": valid,
        "correct": int(valid and normalize(answer) == normalize(gold)),
        "scorer": "hotpot-normalized-exact-match-v1",
    }
