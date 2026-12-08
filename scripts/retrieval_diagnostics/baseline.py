import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from causal_eval.pilot.data import score
from retrieval_diagnostics.evidence import support_audit


def grade(raw, gold):
    g = score(raw, gold)
    try:
        parsed = json.loads(raw)
        strict = (
            isinstance(parsed, dict)
            and set(parsed) == {"answer"}
            and isinstance(parsed["answer"], str)
            and bool(parsed["answer"].strip())
        )
    except (ValueError, TypeError):
        strict = False
    return {
        **g,
        "strict_format_valid": strict,
        "unknown": g["format_valid"] and g["parsed_answer"].strip().casefold() == "unknown",
        "raw_exact": g["format_valid"] and g["parsed_answer"] == gold,
    }


def labels(g, final, history, status="complete"):
    result = []
    if status != "complete":
        result.append("execution_failure")
    if not g["format_valid"]:
        result.append("scorer_format_error")
    if not g["strict_format_valid"]:
        result.append("strict_output_format_error")
    if g["unknown"]:
        result.append("unknown")
    if g["format_valid"] and not g["unknown"] and not g["correct"]:
        result.append("normalized_em_mismatch")
    if not g["raw_exact"] and g["correct"]:
        result.append("normalization_rescued")
    if not final["all_titles"]:
        result.append("final_support_document_missing")
    if any(f["loss"] == "truncated_or_packed" for f in final["facts"]):
        result.append("final_support_sentence_truncated_or_packed")
    if final["all_titles"] and not final["all_sentences"]:
        result.append("title_hit_without_all_sentences")
    if history["all_sentences"] and not g["correct"]:
        result.append("all_support_sentences_visible_but_wrong_UNRESOLVED")
    return result


def summarize(rows):
    by_question = defaultdict(list)
    for r in rows:
        by_question[r["question_id"]].append(r)
    averages = []
    for q, items in sorted(by_question.items()):
        averages.append(
            {
                "question_id": q,
                **{
                    name: sum(float(r[name]) for r in items) / len(items)
                    for name in [
                        "correct",
                        "unknown",
                        "format_error",
                        "strict_format_error",
                        "final_document_recall",
                        "final_sentence_recall",
                        "history_sentence_recall",
                        "final_all_sentences",
                        "history_all_sentences",
                    ]
                },
                "branches": len(items),
            }
        )
    keys = [
        "correct",
        "unknown",
        "format_error",
        "strict_format_error",
        "final_document_recall",
        "final_sentence_recall",
        "history_sentence_recall",
        "final_all_sentences",
        "history_all_sentences",
    ]
    counts = Counter(label for r in rows for label in r["labels"])
    overlaps = Counter(
        "|".join(sorted([a, b]))
        for r in rows
        for i, a in enumerate(r["labels"])
        for b in r["labels"][i + 1 :]
    )
    return {
        "independent_questions": len(by_question),
        "branch_denominator": len(rows),
        "question_macro": {
            name: sum(r[name] for r in averages) / max(1, len(averages)) for name in keys
        },
        "branch_counts": {
            "correct": sum(r["correct"] for r in rows),
            "unknown": sum(r["unknown"] for r in rows),
            "format_error": sum(r["format_error"] for r in rows),
        },
        "failures": sum(r["status"] != "complete" for r in rows),
        "labels": {
            k: {
                "count": v,
                "branch_denominator": len(rows),
                "fraction": v / max(1, len(rows)),
                "questions": len({r["question_id"] for r in rows if k in r["labels"]}),
            }
            for k, v in counts.items()
        },
        "label_overlaps": dict(overlaps),
        "per_question": averages,
        "inference": "Exploratory equal-question means; no qualified CI or equivalence claim",
    }


def rebuild(archive, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    corpus = {d["id"]: d for d in archive.retriever.corpus}
    rows = []
    for run in archive.runs:
        if run["stage"] != "main" or run["kind"] == "prefix":
            continue
        state = run.get("answer_state", {})
        q = archive.by_question[run["task_id"]]
        g = grade(state.get("raw_answer", ""), q["answer"])
        if g["correct"] != run["correct"]:
            raise ValueError("Rebuilt correctness differs from archived run")
        final = support_audit(q, state.get("evidence_final", []), corpus)
        hist = support_audit(
            q, state.get("evidence_first", []) + state.get("evidence_final", []), corpus
        )
        calls = archive.by_call[run["run_id"]]
        answers = [c for c in calls if c["stage"] == "answer" and c["status"] == "complete"]
        if run["status"] == "complete" and len(answers) != 1:
            raise ValueError("Missing archived answer request")
        answer = answers[0] if answers else {}
        if answers and answer["messages"] != state["messages"][:-1]:
            raise ValueError("Answer evidence/request mismatch")
        row = {
            "run_id": run["run_id"],
            "question_id": q["id"],
            "prefix_id": run["prefix_id"],
            "method": run["method"],
            "arm": run["arm"],
            "status": run["status"],
            "correct": g["correct"],
            "unknown": g["unknown"],
            "format_error": not g["format_valid"],
            "strict_format_error": not g["strict_format_valid"],
            "grading": g,
            "final_support": final,
            "history_support": hist,
            "final_document_recall": final["document_recall"],
            "final_sentence_recall": final["sentence_recall"],
            "history_sentence_recall": hist["sentence_recall"],
            "final_all_sentences": final["all_sentences"],
            "history_all_sentences": hist["all_sentences"],
            "query_final": state.get("query_final"),
            "notes": state.get("notes"),
            "evidence_first": state.get("evidence_first", []),
            "evidence_final": state.get("evidence_final", []),
            "answer_usage": answer.get("usage"),
            "answer_cost_estimate_usd": answer.get("charged_estimate_usd"),
            "answer_latency_seconds": answer.get("duration_seconds"),
            "answer_request_hash": answer.get("request_hash"),
            "labels": labels(g, final, hist, run["status"]),
            **archive.identity,
        }
        rows.append(row)
    groups = {}
    archived = archive.read("analysis/analysis.json")["effects"]["methods"]
    for method in ["full", "after_plan", "after_retrieval1", "after_read"]:
        for arm in ["A", "B"]:
            subset = [r for r in rows if r["method"] == method and r["arm"] == arm]
            summary = summarize(subset)
            if (
                abs(
                    summary["question_macro"]["correct"]
                    - archived[method]["a_correct" if arm == "A" else "b_correct"]
                )
                > 1e-12
            ):
                raise ValueError("Archive report numerical mismatch")
            groups[method + "/" + arm] = summary
    paired = defaultdict(dict)
    for r in rows:
        if r["method"] == "after_read":
            paired[(r["question_id"], r["prefix_id"])][r["arm"]] = r
    transitions = []
    for (qid, prefix), arms in sorted(paired.items()):
        a, b = arms["A"], arms["B"]
        transition = (
            "correct_to_wrong"
            if a["correct"] and not b["correct"]
            else "wrong_to_correct"
            if b["correct"] and not a["correct"]
            else "both_correct"
            if a["correct"]
            else "both_wrong"
        )
        transitions.append(
            {
                "question_id": qid,
                "prefix_id": prefix,
                "A_run": a["run_id"],
                "B_run": b["run_id"],
                "transition": transition,
                "document_recall_change": b["final_document_recall"] - a["final_document_recall"],
                "sentence_recall_change": b["final_sentence_recall"] - a["final_sentence_recall"],
            }
        )
    review = []
    categories = [
        "correct_to_wrong",
        "wrong_to_correct",
        "all_support_sentences_visible_but_wrong_UNRESOLVED",
        "final_support_document_missing",
    ]
    for category in categories:
        candidates = (
            [t for t in transitions if t["transition"] == category]
            if category in categories[:2]
            else [r for r in rows if r["method"] == "after_read" and category in r["labels"]]
        )
        for item in sorted(
            candidates, key=lambda r: sha256((category + str(r)).encode()).hexdigest()
        )[:6]:
            ids = [item["A_run"], item["B_run"]] if "A_run" in item else [item["run_id"]]
            records = [r for r in rows if r["run_id"] in ids]
            review.append(
                {
                    "category": category,
                    "evidence_records": records,
                    "question": archive.by_question[records[0]["question_id"]]["question"],
                    "human_confirmed_labels": [],
                    "hypotheses_to_review": [
                        "bridge_entity_or_query_error",
                        "incorrect_notes_or_history_interference",
                        "reasoning_or_answer_expression_error",
                    ],
                    "status": "UNREVIEWED; cannot determine mechanism from final error alone",
                }
            )
    changes = []
    qa = {r["question_id"]: r for r in groups["after_read/A"]["per_question"]}
    qb = {r["question_id"]: r for r in groups["after_read/B"]["per_question"]}
    for qid in sorted(qa):
        changes.append(
            {
                "question_id": qid,
                "question": archive.by_question[qid]["question"],
                "A": qa[qid],
                "B": qb[qid],
                "accuracy_change": qb[qid]["correct"] - qa[qid]["correct"],
                "sentence_recall_change": qb[qid]["final_sentence_recall"]
                - qa[qid]["final_sentence_recall"],
            }
        )
    (out / "per-question-changes.json").write_text(
        json.dumps(changes, ensure_ascii=False, indent=2)
    )
    result = {
        "identity": archive.identity,
        "groups": groups,
        "after_read_transitions": dict(Counter(t["transition"] for t in transitions)),
        "transition_denominator": len(transitions),
        "baseline_numbers_match_archive": True,
        "all_rows": len(rows),
        "real_new_calls": 0,
        "automatic_vs_human": "All labels deterministic detection; mechanism hypotheses unconfirmed. Multi-label overlaps retained.",
    }
    for name, data in [
        ("baseline.json", result),
        ("source-audit.json", archive.audit()),
        ("transitions.json", transitions),
        ("human-review.json", review),
    ]:
        (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2))
    (out / "baseline-records.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    )
    return result
