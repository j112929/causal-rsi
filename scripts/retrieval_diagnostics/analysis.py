"""Backward-compatible diagnostic analysis, including budget-paused panels."""

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from retrieval_diagnostics.baseline import grade, labels, summarize

TERMINAL = {"complete", "failed", "blocked"}
COMPARISONS = [
    ("oracle_history", "original_top3"),
    ("oracle_no_notes", "oracle_history"),
    ("oracle_clean", "oracle_history"),
    ("original_top8", "original_top3"),
    ("budget_rerank3", "budget_top3"),
]


def timing(records, field):
    values = [r.get(field) for r in records]
    known = [float(x) for x in values if isinstance(x, (int, float))]
    return {
        "known_sum_seconds": sum(known),
        "measured_records": len(known),
        "unknown_records": len(values) - len(known),
        "total_seconds": sum(known) if len(known) == len(values) else None,
    }


def costs(calls):
    usage = {}
    for name in ["input_tokens", "output_tokens", "cached_tokens"]:
        values = [(c.get("usage") or {}).get(name) for c in calls]
        known = [x for x in values if isinstance(x, (int, float))]
        usage[name] = {
            "known_sum": sum(known),
            "unknown_attempts": len(values) - len(known),
            "total": sum(known) if len(known) == len(values) else None,
        }
    known_usage = [
        c
        for c in calls
        if c.get("status") == "complete"
        and c.get("usage")
        and all(
            isinstance(c["usage"].get(k), (int, float)) for k in ["input_tokens", "output_tokens"]
        )
    ]
    charges = [c.get("charged_estimate_usd") for c in calls]
    return {
        "tokens": usage,
        "recorded_model_attempts": len(calls),
        "http_attempts": sum(c.get("real", True) for c in calls),
        "retries": sum(c.get("attempt", 1) > 1 for c in calls),
        "unknown_usage_attempts": sum(
            not c.get("usage")
            or any(c["usage"].get(k) is None for k in ["input_tokens", "output_tokens"])
            for c in calls
        ),
        "known_usage_priced_cost_usd": sum(c.get("charged_estimate_usd") or 0 for c in known_usage),
        "unknown_or_reserved_cost_usd": sum(
            (c.get("charged_estimate_usd") or 0) for c in calls if c not in known_usage
        ),
        "charged_or_reserved_known_sum_usd": sum(x for x in charges if isinstance(x, (int, float))),
        "missing_charge_records": sum(not isinstance(x, (int, float)) for x in charges),
        "model_latency": timing(calls, "duration_seconds"),
        "billing": "Usage-priced estimates and retained reservations, not invoices. Missing usage is unknown, not zero.",
    }


def analyze(raw, out):
    raw = Path(raw)
    out = Path(out)
    manifest = json.loads((raw / "manifest.json").read_text())
    # Stable source identity: resume/rebuild this source, never overwrite another run/phase.
    version = manifest.get("config", {}).get("version", manifest.get("schema", "legacy"))
    backend = manifest.get("backend", "legacy-unknown")
    phase = manifest.get("phase", "legacy-all")
    source = {
        "experiment_version": version,
        "backend": backend,
        "phase": phase,
        "source_manifest_sha256": sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
        "source_origin": str(raw.resolve()),
    }
    run_identity = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    source["run_identity"] = run_identity

    def slug(value):
        text = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(value))
        return text if text not in {"", ".", ".."} else "unknown"

    out = out / slug(version) / slug(backend) / slug(phase) / run_identity
    out.mkdir(parents=True, exist_ok=True)
    guard = out / "source.json"
    if guard.exists() and json.loads(guard.read_text()) != source:
        raise FileExistsError("Analysis destination belongs to a different source")
    if (out / "analysis.json").exists() and not guard.exists():
        raise FileExistsError("Unidentified analysis asset exists; refusing overwrite")
    guard.write_text(json.dumps(source, indent=2))
    jobs = [json.loads(x) for x in (raw / "runs.jsonl").read_text().splitlines()]
    calls = [json.loads(x) for x in (raw / "calls.jsonl").read_text().splitlines()]
    if len({j["run_id"] for j in jobs}) != len(jobs):
        raise ValueError("Duplicate run IDs in exported panel")
    conditions = (
        manifest.get("phase_conditions")
        or manifest.get("config", {}).get("conditions")
        or sorted({j["condition"] for j in jobs})
    )
    nq = manifest.get("question_limit") or 50
    schedule = manifest.get("schedule")
    expected = len(schedule) if schedule is not None else nq * 3 * len(conditions)
    counts = Counter(j["status"] for j in jobs)
    terminal = [j for j in jobs if j["status"] in TERMINAL]
    complete = len(terminal) == expected and len(jobs) == expected
    if schedule is not None:
        complete = complete and {j["run_id"] for j in jobs} == {j["run_id"] for j in schedule}
    # Legacy exports have no explicit schedule: check balanced question/prefix cells as well.
    if complete:
        expected_cells = {
            (c, q, p)
            for c in conditions
            for q in {j["question_id"] for j in jobs}
            for p in range(3)
        }
        complete = (
            len({j["question_id"] for j in jobs}) == nq
            and {(j["condition"], j["question_id"], j["prefix_id"]) for j in jobs} == expected_cells
        )
    observed_ids = {j["run_id"] for j in jobs}
    events_path = raw / "events.jsonl"
    events = (
        [json.loads(x) for x in events_path.read_text().splitlines()]
        if events_path.exists()
        else []
    )
    started = {c["job"] for c in calls} | {e["job"] for e in events if e["kind"] == "model"}
    progress = {
        "scheduled_tasks": expected,
        "observed_job_records": len(jobs),
        "terminal_tasks": len(terminal),
        "model_started_jobs": len(started),
        "completed": counts["complete"],
        "paused_budget": counts["paused_budget"],
        "failed": counts["failed"],
        "blocked": counts["blocked"],
        "pending": counts["pending"],
        "not_started": max(0, expected - len(jobs)),
        "remaining_nonterminal": expected - len(terminal),
        "status_counts": dict(counts),
        "not_started_ids": [j["run_id"] for j in schedule if j["run_id"] not in observed_ids]
        if schedule is not None
        else None,
        "schedule_scope": "explicit manifest schedule"
        if schedule is not None
        else "legacy inferred design; unobserved IDs unavailable",
    }
    rows = []
    for j in terminal:
        g = j.get("grading", grade("", ""))
        f = j["final_support"]
        h = j["history_support"]
        rows.append(
            {
                **j,
                "correct": g["correct"],
                "unknown": g["unknown"],
                "format_error": not g["format_valid"],
                "strict_format_error": not g.get("strict_format_valid", g["format_valid"]),
                "final_document_recall": f["document_recall"],
                "final_sentence_recall": f["sentence_recall"],
                "history_sentence_recall": h["sentence_recall"],
                "final_all_sentences": f["all_sentences"],
                "history_all_sentences": h["all_sentences"],
                "labels": labels(g, f, h, j["status"]),
            }
        )
    groups = {}
    for condition in conditions:
        subset = [r for r in rows if r["condition"] == condition]
        observed = [j for j in jobs if j["condition"] == condition]
        g = summarize(subset)
        g["outcome_scope"] = (
            "terminal observations only; full-panel accuracy withheld unless complete"
        )
        g["failures"] = sum(r["status"] == "failed" for r in subset)
        g["blocked"] = sum(r["status"] == "blocked" for r in subset)
        g["paused_budget"] = sum(j["status"] == "paused_budget" for j in observed)
        ids = {j["run_id"] for j in observed}
        g["usage_cost"] = costs([c for c in calls if c["job"] in ids])
        g["local_latency"] = {
            name: timing(observed, name)
            for name in [
                "retrieval_seconds",
                "rerank_seconds",
                "restore_seconds",
                "packing_seconds",
                "wall_seconds",
            ]
        }
        g["local_latency"]["wall_seconds_known_lower_bound"] = timing(
            observed, "wall_seconds_known"
        )
        g["visible_support_errors"] = {}
        for scope, key in [("final", "final_all_sentences"), ("history", "history_all_sentences")]:
            visible = [r for r in subset if r["status"] == "complete" and r[key]]
            g["visible_support_errors"][scope] = {
                "wrong_completed_answers": sum(not r["correct"] for r in visible),
                "completed_answer_denominator": len(visible),
                "not_completed_with_constructed_support_visible": sum(
                    r["status"] != "complete" and r[key] for r in subset
                ),
                "interpretation": "Automatic visibility and EM fact, not a confirmed reasoning failure",
            }
        if not complete:
            g["question_macro"]["correct"] = None
            for q in g["per_question"]:
                q["correct"] = None
        groups[condition] = g
    result = {
        "backend": manifest["backend"],
        "status": (
            "REAL EXPLORATORY"
            if manifest["backend"] == "real"
            else "OFFLINE FIXTURE; not model-performance evidence"
        )
        if complete
        else "INCOMPLETE; full-panel accuracy and contrasts unavailable",
        "complete_panel": complete,
        "progress": progress,
        "usage_cost": costs(calls),
        "groups": groups,
        "contrasts": {},
        "paired_diagnostics": {},
        "manifest": manifest,
        "inference": "Equal-question point estimates only; no qualified confirmatory CI, equivalence, or automatic mechanism attribution. Paused tasks are not failures or incorrect answers.",
    }
    calls_by_job = defaultdict(list)
    for call in calls:
        calls_by_job[call["job"]].append(call)
    observed = {j["run_id"]: j for j in jobs}
    per_prefix = []
    for scheduled in schedule if schedule is not None else jobs:
        job = observed.get(scheduled["run_id"])
        item = {k: scheduled[k] for k in ["run_id", "question_id", "prefix_id", "condition"]}
        item.update(
            status=job["status"] if job else "not_started",
            backend=manifest["backend"],
            local_input_token_estimate=job.get("input_token_estimate") if job else None,
            local_final_evidence_token_estimate=job.get("final_evidence_token_estimate")
            if job
            else None,
            document_count=job.get("document_count") if job else None,
            wall_seconds=job.get("wall_seconds") if job else None,
            provider_usage=costs(calls_by_job[item["run_id"]])
            if calls_by_job[item["run_id"]]
            else None,
            observed_correct=job.get("grading", {}).get("correct")
            if job and job["status"] in TERMINAL
            else None,
            final_all_support_visible=job.get("final_support", {}).get("all_sentences")
            if job
            else None,
        )
        per_prefix.append(item)
    result["per_prefix_records"] = per_prefix
    if complete:
        for b, a in COMPARISONS:
            if not {a, b} <= set(conditions):
                continue
            lookup = {(r["question_id"], r["prefix_id"], r["condition"]): r for r in rows}
            transitions = Counter()
            differences = defaultdict(list)
            per_prefix = []
            for q, p, c in sorted(lookup):
                if c != a:
                    continue
                ra, rb = lookup[q, p, a], lookup[q, p, b]
                va, vb = ra["correct"], rb["correct"]
                name = (
                    "correct_to_wrong"
                    if va and not vb
                    else "wrong_to_correct"
                    if vb and not va
                    else "both_correct"
                    if va
                    else "both_wrong"
                )
                transitions[name] += 1
                differences[q].append(vb - va)
                per_prefix.append(
                    {
                        "question_id": q,
                        "prefix_id": p,
                        "transition": name,
                        "A_status": ra["status"],
                        "B_status": rb["status"],
                        "input_token_difference": rb.get("input_token_estimate", 0)
                        - ra.get("input_token_estimate", 0)
                        if ra.get("input_token_estimate") is not None
                        and rb.get("input_token_estimate") is not None
                        else None,
                    }
                )
            name = b + " - " + a
            delta = sum(sum(v) / len(v) for v in differences.values()) / len(differences)
            result["contrasts"][name] = delta
            result["paired_diagnostics"][name] = {
                "point_difference": delta,
                "independent_questions": len(differences),
                "paired_prefixes": len(per_prefix),
                "transitions": dict(transitions),
                "pairs_with_failure_or_blocked": sum(
                    r["A_status"] != "complete" or r["B_status"] != "complete" for r in per_prefix
                ),
                "per_prefix": per_prefix,
                "interpretation": "Failed/blocked terminal branches score zero; transitions with them do not establish an answer reasoning mechanism.",
            }
    result["analysis_identity"] = source
    result["analysis_path"] = str((out / "analysis.json").resolve())
    result["raw_revision"] = {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in [raw / "runs.jsonl", raw / "calls.jsonl"]
    }
    (out / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result
