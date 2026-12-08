"""Unified offline-first paper-study entry point."""

import argparse
import json
from pathlib import Path

from paper_research.data import prepare
from paper_research.planning import budget
from paper_research.runner import identity, run


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=Path("artifacts/paper-study-v2"))
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--hotpot-source", type=Path, required=True)
    a = sub.add_parser("budget")
    a.add_argument("--workflow", choices=["all", "qa", "numeric"], default="all")
    a = sub.add_parser("validate")
    a.add_argument("--workflow", choices=["all", "qa", "numeric"], default="all")
    a = sub.add_parser("run")
    a.add_argument("--workflow", choices=["qa", "numeric"], required=True)
    a.add_argument("--phase", choices=["smoke", "design", "confirmation"], required=True)
    a.add_argument("--backend", choices=["offline", "real"], default="offline")
    a.add_argument("--approve-new-paid", action="store_true")
    a.add_argument("--budget-usd", type=float)
    a.add_argument("--proof", type=Path)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == "prepare":
        result = prepare(args.hotpot_source, Path("data/paper-study-v1"))
    elif args.command == "budget":
        result = budget(args.workflow)
        (args.output / "budget.json").write_text(json.dumps(result, indent=2))
    elif args.command == "validate":
        workflows = ["qa", "numeric"] if args.workflow == "all" else [args.workflow]
        results = {w: run(w, "smoke", args.output / (w + "-offline")) for w in workflows}
        passed = all(
            r["complete_panel"]
            and r["calls"] == 0
            and r["failed"] == 0
            and r["model_events_fixture_only"] == 28
            for r in results.values()
        )
        result = {
            "passed": passed,
            "identity_rule": "workflow-scoped-v2",
            "identities": {w: identity(w) for w in workflows},
            "workflows": results,
            "real_calls": 0,
            "scope": "Offline fixtures only; no real effect, accuracy, cost saving or inference result",
        }
        (args.output / "validation.json").write_text(json.dumps(result, indent=2))
    else:
        result = run(
            args.workflow,
            args.phase,
            args.output / (args.workflow + "-" + args.phase + "-" + args.backend),
            args.backend,
            args.approve_new_paid,
            args.budget_usd,
            args.proof,
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
