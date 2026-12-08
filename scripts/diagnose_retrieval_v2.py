"""Versioned staged retrieval diagnostics. No paid calls by default."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from retrieval_diagnostics.archive import Archive
from retrieval_diagnostics.evidence import without_read_notes
from retrieval_diagnostics.experiment import analyze, identity, run
from retrieval_diagnostics.v2 import config, prepare


def validate(archive, root):
    root = Path(root)
    plan = root / "plan"
    c = config()
    rows = [json.loads(x) for x in (plan / "cases.jsonl").read_text().splitlines()]
    grouped = {}
    for r in rows:
        grouped.setdefault((r["question_id"], r["prefix_id"]), {})[r["condition"]] = r
    checks = {
        "complete_1200_cases": len(rows) == 1200 and len(grouped) == 150,
        "same_upper_limits": all(
            r["input_token_estimate"] <= 6000
            and (not r["packing"] or r["packing"]["evidence_tokens"] <= 1400)
            for r in rows
        ),
        "no_notes_only_edit": all(
            without_read_notes(g["oracle_history"]["messages"][:-1])
            == g["oracle_no_notes"]["messages"][:-1]
            and g["oracle_history"]["messages"][-1] == g["oracle_no_notes"]["messages"][-1]
            for g in grouped.values()
        ),
        "shared_prefix_seed_query": all(
            len({r[k] for r in g.values()}) == 1
            for g in grouped.values()
            for k in ["prefix_hash", "seed", "query_final", "snapshot_hash"]
        ),
        "oracle_full_support": all(
            r["final_support"]["all_sentences"]
            for r in rows
            if r["condition"].startswith("oracle_")
        ),
        "oracle_clean": all(len(g["oracle_clean"]["messages"]) == 3 for g in grouped.values()),
    }
    for phase, n in [("oracle", 30), ("rerank", 18)]:
        out = root / "offline" / phase
        first = run(archive, plan, out, limit_questions=2, study=c, phase=phase)
        second = run(archive, plan, out, limit_questions=2, study=c, phase=phase)
        result = analyze(out / "raw", root / "offline" / f"{phase}-analysis")
        checks[phase + "_dedup_no_http"] = (
            first == second
            and first["jobs"] == n
            and first["calls"] == 0
            and result["complete_panel"]
        )
    proof = {
        "passed": all(checks.values()),
        "checks": checks,
        "identity": identity(archive, c),
        "plan_sha256": sha256((plan / "cases.jsonl").read_bytes()).hexdigest(),
        "real_calls": 0,
        "new_answers": "OFFLINE FIXTURE ONLY",
    }
    (root / "offline/validation.json").write_text(json.dumps(proof, indent=2))
    return proof


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=Path("artifacts/retrieval-diagnostics-v2"))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    sub.add_parser("validate")
    r = sub.add_parser("run")
    r.add_argument("--phase", choices=["oracle", "rerank"], required=True)
    r.add_argument("--backend", choices=["offline", "real"], default="offline")
    r.add_argument("--approve-new-paid", action="store_true")
    r.add_argument("--budget-usd", type=float)
    r.add_argument("--validation", type=Path)
    r.add_argument("--limit-questions", type=int)
    a = sub.add_parser("analyze")
    a.add_argument("--raw-dir", type=Path, required=True)
    args = p.parse_args()
    root = args.output
    if args.command == "analyze":
        result = analyze(args.raw_dir, root / "analysis")
    else:
        archive = Archive()
        if args.command == "prepare":
            result = prepare(archive, root / "plan")
        elif args.command == "validate":
            result = validate(archive, root)
        else:
            result = run(
                archive,
                root / "plan",
                root / (args.backend + "-" + args.phase),
                args.backend,
                args.approve_new_paid,
                args.budget_usd,
                args.validation,
                args.limit_questions,
                study=config(),
                phase=args.phase,
            )
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k
                in [
                    "status",
                    "passed",
                    "checks",
                    "jobs",
                    "calls",
                    "backend",
                    "real_calls",
                    "progress",
                    "analysis_path",
                ]
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
