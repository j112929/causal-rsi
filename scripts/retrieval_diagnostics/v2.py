"""Version-two study preparation; reuses the repaired, metered runtime."""

import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import yaml

from causal_eval.pilot.config import PilotConfig
from retrieval_diagnostics.experiment import cases, identity


def config():
    c = yaml.safe_load(Path("configs/retrieval-diagnostics-v2/study.yaml").read_text())
    if c["version"] != "retrieval-diagnostics-v2" or c["model"] != "gpt-4.1-mini-2025-04-14":
        raise ValueError("Invalid v2 model/version")
    if len(set(c["conditions"])) != 8 or "oracle_no_notes" not in c["conditions"]:
        raise ValueError("Invalid v2 conditions")
    return c


def distribution(values):
    a = np.asarray(values, float)
    return (
        {
            "n": len(a),
            "mean": float(a.mean()),
            "min": float(a.min()),
            "p05": float(np.quantile(a, 0.05)),
            "median": float(np.median(a)),
            "p95": float(np.quantile(a, 0.95)),
            "max": float(a.max()),
        }
        if len(a)
        else None
    )


def input_audit(rows):
    records = []
    groups = {}
    lookup = {}
    for r in rows:
        facts = zip(r["prepack_support"]["facts"], r["final_support"]["facts"], strict=True)
        lost = sum(a["sentence_visible"] and not b["sentence_visible"] for a, b in facts)
        record = {
            k: r[k]
            for k in [
                "question_id",
                "prefix_id",
                "condition",
                "input_token_estimate",
                "final_evidence_token_estimate",
                "document_count",
                "blocked",
            ]
        }
        record.update(
            final_all_support_visible=r["final_support"]["all_sentences"],
            history_all_support_visible=r["history_support"]["all_sentences"],
            final_sentence_recall=r["final_support"]["sentence_recall"],
            packing_lost_fact_occurrences=lost,
        )
        records.append(record)
        lookup[(r["question_id"], r["prefix_id"], r["condition"])] = record
    for condition in config()["conditions"]:
        subset = [r for r in records if r["condition"] == condition]
        groups[condition] = {
            "prefixes": len(subset),
            "independent_questions": len({r["question_id"] for r in subset}),
            "input_tokens": distribution([r["input_token_estimate"] for r in subset]),
            "final_evidence_tokens": distribution(
                [r["final_evidence_token_estimate"] for r in subset]
            ),
            "documents": distribution([r["document_count"] for r in subset]),
            "all_final_support_visible_fraction": sum(
                r["final_all_support_visible"] for r in subset
            )
            / len(subset),
            "packing_lost_fact_occurrences": sum(
                r["packing_lost_fact_occurrences"] for r in subset
            ),
            "blocked": sum(r["blocked"] for r in subset),
        }
    comparisons = [
        ("oracle_history", "original_top3"),
        ("oracle_no_notes", "oracle_history"),
        ("oracle_clean", "oracle_history"),
        ("original_top8", "original_top3"),
        ("budget_top8", "budget_top3"),
        ("budget_rerank3", "budget_top3"),
    ]
    paired = {}
    for b, a in comparisons:
        differences = []
        for (q, p, c), r in lookup.items():
            if c != a:
                continue
            other = lookup[q, p, b]
            differences.append(
                {
                    "question_id": q,
                    "prefix_id": p,
                    "input_token_difference": other["input_token_estimate"]
                    - r["input_token_estimate"],
                    "final_evidence_token_difference": other["final_evidence_token_estimate"]
                    - r["final_evidence_token_estimate"],
                }
            )
        per_question = defaultdict(list)
        for r in differences:
            per_question[r["question_id"]].append(r["input_token_difference"])
        paired[b + " - " + a] = {
            "per_prefix": differences,
            "prefix_length_distribution": distribution(
                [r["input_token_difference"] for r in differences]
            ),
            "question_mean_length_distribution": distribution(
                [np.mean(v) for v in per_question.values()]
            ),
        }
    return {
        "scope": "Constructed input estimates, not provider usage. Same upper limits, NOT equal actual lengths. No filler or length matching.",
        "records": records,
        "groups": groups,
        "paired_length_differences": paired,
    }


def prepare(archive, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    c = config()
    ident = identity(archive, c)
    manifest = out / "manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != ident:
            raise ValueError("Changed v2 execution identity; use fresh output")
        if (out / "budget.json").exists():
            return json.loads((out / "budget.json").read_text())
    begin = perf_counter()
    rows = list(cases(archive, study=c))
    assert len(rows) == 1200
    manifest.write_text(json.dumps(ident, indent=2))
    (out / "cases.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    )
    (out / "input-audit.json").write_text(
        json.dumps(input_audit(rows), ensure_ascii=False, indent=2)
    )
    cfg = PilotConfig()
    phases = {}
    smoke_ids = set(sorted(archive.by_question)[:2])
    for phase, conditions in c["phases"].items():
        phases[phase] = {}
        for name, subset in [
            ("main", [r for r in rows if r["condition"] in conditions]),
            (
                "smoke",
                [r for r in rows if r["condition"] in conditions and r["question_id"] in smoke_ids],
            ),
        ]:
            calls = len(subset)
            inp = sum(r["input_token_estimate"] for r in subset)
            one_attempt_max = (
                calls
                * (
                    (cfg.max_input_tokens + 512) * cfg.prices_per_million["input"]
                    + 128 * cfg.prices_per_million["output"]
                )
                / 1e6
            )
            phases[phase][name] = {
                "answer_calls_without_retries": calls,
                "input_token_estimate": inp,
                "output_token_cap": calls * 128,
                "no_cache_output_cap_projection_usd": (inp * 0.4 + calls * 128 * 1.6) / 1e6,
                "one_attempt_reservation_bound_usd": one_attempt_max,
                "retry_reservation_additional_usd": one_attempt_max * (cfg.max_attempts - 1),
                "all_attempt_reservation_bound_usd": one_attempt_max * cfg.max_attempts,
                "extra_retry_attempts_max": calls * (cfg.max_attempts - 1),
                "question_count": len({r["question_id"] for r in subset}),
            }
    result = {
        "version": c["version"],
        "status": "NEW PAID CALLS NOT AUTHORIZED / NOT RUN",
        "phases": phases,
        "plan_sha256": sha256((out / "cases.jsonl").read_bytes()).hexdigest(),
        "preparation_seconds": perf_counter() - begin,
        "historical_sunk_prefix_usd": 0.0730816,
        "historical_sunk_campaign_usd": 1.1898816,
        "sunk_cost_scope": "Both are prior-study estimates; prefix is a component of campaign, do not add them together. Reused prefixes incur zero new plan/read calls.",
        "prices": cfg.prices_per_million,
        "price_source": cfg.price_source,
        "price_status": "Configured prior public rates, usage-priced estimate not invoice; recheck before paid approval",
        "stage_policy": "Oracle+original controls first; reranking remains optional, requires separate explicit authorization. Separate smoke adds calls; main reruns its two questions.",
        "real_calls": 0,
    }
    (out / "budget.json").write_text(json.dumps(result, indent=2))
    return result
