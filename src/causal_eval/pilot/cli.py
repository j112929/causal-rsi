import argparse
import json
from pathlib import Path

from causal_eval.pilot.analysis import analyze
from causal_eval.pilot.budget import budget_estimate
from causal_eval.pilot.config import digest, load_config
from causal_eval.pilot.data import prepare
from causal_eval.pilot.runner import PilotRunner
from causal_eval.pilot.validation import validate


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Versioned real-agent pilot; paid API calls gated")
    parser.add_argument("--config", default="configs/pilot-v1/pilot.yaml")
    parser.add_argument("--dataset", default="data/pilot-v1")
    parser.add_argument("--output", default="artifacts/pilot-v1")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--source-parquet")
    sub.add_parser("budget")
    sub.add_parser("validate")
    p = sub.add_parser("run")
    p.add_argument("--stage", choices=["smoke", "recovery", "main"], required=True)
    p.add_argument("--backend", choices=["offline", "real"], default="offline")
    p.add_argument("--approve-paid", action="store_true")
    p.add_argument("--validation", help="Passed offline validation.json required before real smoke")
    p = sub.add_parser("analyze")
    p.add_argument("--raw-dir", help="Analyze exported JSONL without SQLite or API access")
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    data = Path(args.dataset)
    output = Path(args.output)
    if args.command == "prepare":
        print(
            json.dumps(
                prepare(cfg, data, Path(args.source_parquet) if args.source_parquet else None),
                indent=2,
            )
        )
    elif args.command == "budget":
        output.mkdir(parents=True, exist_ok=True)
        estimate = budget_estimate(cfg)
        (output / "budget-estimate.json").write_text(json.dumps(estimate, indent=2))
        print(json.dumps(estimate, indent=2))
    elif args.command == "validate":
        report = validate(cfg, data, output)
        print(json.dumps(report, indent=2))
        if not report["passed"]:
            raise SystemExit(1)
    else:
        if args.command == "analyze":
            # Analysis never constructs a paid model or sends network requests.
            from causal_eval.pilot.ledger import RecordedLedger

            ledger = RecordedLedger(Path(args.raw_dir) if args.raw_dir else output / "raw")
            print(
                json.dumps(
                    {
                        "report": str(output / "analysis/report.md"),
                        "status": analyze(ledger, output / "analysis")["status"],
                    }
                )
            )
            return
        runner = PilotRunner(
            cfg, data, output, real=args.backend == "real", approved=args.approve_paid
        )
        try:
            if args.backend == "real":
                if not args.validation:
                    raise ValueError("Pass matching offline --validation before any real stage")
                evidence = json.loads(Path(args.validation).read_text())
                for field in ["protocol_hash", "dataset_manifest_hash", "source_hash"]:
                    if evidence.get(field) != runner.ledger.manifest[field]:
                        raise ValueError("Offline validation does not match current " + field)
                if evidence.get("dependency_hash") != digest(
                    runner.ledger.manifest["dependencies"]
                ):
                    raise ValueError("Offline dependency versions do not match current environment")
                if not evidence.get("passed"):
                    raise ValueError("Offline validation did not pass")
            print(json.dumps(runner.run(args.stage), indent=2))
        finally:
            runner.close()
