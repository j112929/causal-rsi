"""Offline-first retrieval diagnostics. Run from repository root."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from retrieval_diagnostics.archive import Archive
from retrieval_diagnostics.baseline import rebuild
from retrieval_diagnostics.experiment import analyze, identity, prepare, run
from retrieval_diagnostics.report import report


def validate(archive, plan, out):
    out = Path(out)
    plan = Path(plan)
    rows = [json.loads(x) for x in (plan / "cases.jsonl").read_text().splitlines()]
    checks = {
        "complete_1050_cases": len(rows) == 1050,
        "fixed_budget": all(
            r["input_token_estimate"] <= 6000
            and (not r["packing"] or r["packing"]["evidence_tokens"] <= 1400)
            for r in rows
        ),
        "oracle_visible": all(
            r["final_support"]["all_sentences"]
            for r in rows
            if r["condition"].startswith("oracle_")
        ),
        "no_blocked": not any(r["blocked"] for r in rows),
    }
    grouped = {}
    for r in rows:
        grouped.setdefault((r["question_id"], r["prefix_id"]), []).append(r)
    checks["shared_prefix_seed_query"] = all(
        len({r[k] for r in group}) == 1
        for group in grouped.values()
        for k in ["prefix_hash", "snapshot_hash", "seed", "query_final"]
    )
    checks["clean_history"] = all(
        len(r["messages"]) == 3
        and r["messages"][1]["content"] == archive.by_question[r["question_id"]]["question"]
        for r in rows
        if r["condition"] == "oracle_clean"
    )
    first = run(archive, plan, out / "fixture", limit_questions=2)
    second = run(archive, plan, out / "fixture", limit_questions=2)
    checks["dedup_and_zero_http"] = first == second and first["jobs"] == 42 and first["calls"] == 0
    analyze(out / "fixture/raw", out / "fixture-analysis")
    result = {
        "passed": all(checks.values()),
        "identity": identity(archive),
        "plan_sha256": sha256((plan / "cases.jsonl").read_bytes()).hexdigest(),
        "checks": checks,
        "real_calls": 0,
        "backend": "OFFLINE FIXTURE with real historical prefixes; not real diagnostic answers",
    }
    (out / "validation.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--archive", type=Path, default=Path("experiments/pilot-v1/real-evidence.zip")
    )
    parser.add_argument("--data", type=Path, default=Path("data/pilot-v1"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/retrieval-diagnostics-v1"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("baseline")
    sub.add_parser("prepare")
    sub.add_parser("validate")
    sub.add_parser("report")
    p = sub.add_parser("run")
    p.add_argument("--backend", choices=["offline", "real"], default="offline")
    p.add_argument("--approve-new-paid", action="store_true")
    p.add_argument("--budget-usd", type=float)
    p.add_argument("--validation", type=Path)
    p.add_argument("--limit-questions", type=int)
    p = sub.add_parser("analyze")
    p.add_argument("--raw-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    if args.command == "report":
        report(out, Path("docs/retrieval-diagnostics-v1"))
        result = {"status": "Report reconstructed from saved records; no API calls"}
    elif args.command == "analyze":
        result = analyze(args.raw_dir, out / "analysis")
    else:
        archive = Archive(args.archive, args.data)
        if args.command == "baseline":
            result = rebuild(archive, out / "baseline")
        elif args.command == "prepare":
            result = prepare(archive, out / "plan")
        elif args.command == "validate":
            result = validate(archive, out / "plan", out / "offline")
        else:
            result = run(
                archive,
                out / "plan",
                out / ("real" if args.backend == "real" else "fixture"),
                args.backend,
                args.approve_new_paid,
                args.budget_usd,
                args.validation,
                args.limit_questions,
            )
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k
                in {
                    "passed",
                    "checks",
                    "real_calls",
                    "calls_without_retries",
                    "no_cache_usage_projection_usd",
                    "all_attempt_reservation_bound_usd",
                    "jobs",
                    "calls",
                    "backend",
                    "status",
                    "all_rows",
                    "after_read_transitions",
                    "analysis_path",
                }
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
