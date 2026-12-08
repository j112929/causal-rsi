import argparse
import json
from pathlib import Path

from causal_eval.confirmation.analysis import analyze
from causal_eval.confirmation.calibration import calibrate
from causal_eval.confirmation.config import load_config
from causal_eval.confirmation.data import prepare
from causal_eval.confirmation.planning import budget
from causal_eval.confirmation.runner import ConfirmationRunner
from causal_eval.confirmation.validation import validate
from causal_eval.pilot.config import digest
from causal_eval.pilot.runner import source_identity


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Independent late-checkpoint study; new paid approval required"
    )
    p.add_argument("--config", default="configs/confirmation-v2/study.yaml")
    p.add_argument("--dataset", default="data/confirmation-v2")
    p.add_argument("--output", default="artifacts/confirmation-v2")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--source-parquet")
    a = sub.add_parser("calibrate")
    a.add_argument("--tier", choices=["debug", "validation"], default="validation")
    sub.add_parser("budget")
    sub.add_parser("validate")
    a = sub.add_parser("run")
    a.add_argument("--phase", choices=["smoke", "cost", "confirmation"], required=True)
    a.add_argument("--backend", choices=["offline", "real"], default="offline")
    a.add_argument("--approve-new-paid", action="store_true")
    a.add_argument("--validation")
    a.add_argument("--calibration")
    a = sub.add_parser("analyze")
    a.add_argument("--raw-dir")
    a.add_argument("--calibration")
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    data = Path(args.dataset)
    out = Path(args.output)
    if args.command == "prepare":
        print(
            json.dumps(
                prepare(
                    cfg,
                    data,
                    Path("data/pilot-v1/manifest.json"),
                    Path(args.source_parquet) if args.source_parquet else None,
                ),
                indent=2,
            )
        )
        return
    if args.command == "calibrate":
        result = calibrate(cfg, out / ("calibration-" + args.tier), args.tier)
        print(
            json.dumps(
                {
                    "report": str(out / ("calibration-" + args.tier) / "report.md"),
                    "passed": result["passed"],
                    "failed_cells": result["failed_cells"],
                }
            )
        )
        return
    if args.command == "budget":
        out.mkdir(parents=True, exist_ok=True)
        result = budget(cfg, Path("docs/pilot/real-summary.json"))
        (out / "budget.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        return
    if args.command == "validate":
        report = validate(cfg, data, out)
        print(json.dumps(report, indent=2))
        if not report["passed"]:
            raise SystemExit(1)
        return
    if args.command == "analyze":
        c = json.loads(Path(args.calibration).read_text()) if args.calibration else None
        result = analyze(Path(args.raw_dir) if args.raw_dir else out / "raw", out / "analysis", c)
        print(json.dumps({"backend": result["backend"], "report": str(out / "analysis/report.md")}))
        return
    # No old authorization artifact is read or honored here.
    if args.backend == "real":
        if not args.approve_new_paid:
            raise PermissionError("New study-specific paid approval required")
        if not args.validation or not args.calibration:
            raise ValueError("Offline validation and statistical calibration evidence required")
        v = json.loads(Path(args.validation).read_text())
        c = json.loads(Path(args.calibration).read_text())
        identity = source_identity()
        for proof in [v, c]:
            if (
                proof.get("protocol_hash") != digest(cfg.identity())
                or proof.get("source_hash") != identity["source_hash"]
            ):
                raise ValueError("Evidence does not match current source/protocol")
        if not v["passed"] or v.get("dependency_hash") != digest(identity["dependencies"]):
            raise ValueError("Offline validation failed/version mismatch")
        if c["tier"] != "validation":
            raise ValueError("Debug calibration cannot unlock real stages")
        if args.phase == "confirmation" and not c["passed"]:
            raise ValueError("Confirmatory inference blocked by failed calibration cells")
        if args.phase == "cost" and not all(
            e.get("gate_passed", True)
            for cell in c["results"]
            for name, e in cell["results"]["primary"].items()
            if name.startswith("cost_")
        ):
            raise ValueError("Cost interval calibration has not passed")
    runner = ConfirmationRunner(
        cfg, data, out, real=args.backend == "real", approved=args.approve_new_paid
    )
    try:
        if (
            args.backend == "real"
            and runner.ledger.manifest["dataset_manifest_hash"] != v["dataset_manifest_hash"]
        ):
            raise ValueError("Data manifest does not match offline validation")
        print(json.dumps(runner.run_phase(args.phase), indent=2))
    finally:
        runner.close()
