import argparse
import json
import sys
from pathlib import Path

import yaml

from causal_eval import CausalEvaluationRuntime
from causal_eval.adapters.langgraph import offline_rag_adapter
from causal_eval.adapters.mock import MockAdapter
from causal_eval.benchmarks import synthetic_benchmark
from causal_eval.core.schemas import ExperimentResult
from causal_eval.experiment.report import markdown_report
from causal_eval.replay.policy import ReplayPolicy
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.store import TraceStore


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "confirmation":
        from causal_eval.confirmation.cli import main as confirmation_main

        confirmation_main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "pilot":
        from causal_eval.pilot.cli import main as pilot_main

        pilot_main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description="Offline causal agent evaluation")
    parser.add_argument("--data-dir", default=".causal-eval")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ["trace", "experiment"]:
        p = sub.add_parser(command)
        p.add_argument("--config", required=True)
        if command == "experiment":
            p.add_argument("--resume-id")
    p = sub.add_parser("snapshot")
    p.add_argument("--run-id", required=True)
    p = sub.add_parser("replay")
    p.add_argument("--snapshot-id", required=True)
    p.add_argument("--mode", choices=["recorded", "live"], default="live")
    p.add_argument("--recorded-run-id")
    p = sub.add_parser("report")
    p.add_argument("--experiment-id", required=True)
    p.add_argument("--format", choices=["json", "markdown"], default="json")
    p = sub.add_parser("benchmark")
    p.add_argument(
        "--suite",
        choices=["synthetic", "retrieval", "tool", "memory", "research"],
        default="synthetic",
    )
    p.add_argument("--simulations", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    data = Path(args.data_dir)
    store, snapshots = TraceStore(data / "metadata.sqlite"), SnapshotStore(data / "snapshots")

    def runtime(benchmark: str) -> CausalEvaluationRuntime:
        adapter = offline_rag_adapter() if benchmark == "langgraph" else MockAdapter(benchmark)
        return CausalEvaluationRuntime(adapter, store, snapshots)

    if args.command in {"trace", "experiment"}:
        config = yaml.safe_load(Path(args.config).read_text())
        rt = runtime(config.get("adapter", "synthetic"))
        tasks = config.get("tasks", [{"id": "demo"}])
        captured = [
            rt.capture(task, config.get("checkpoint", "before_retrieval")) for task in tasks
        ]
        if args.command == "trace":
            snap = captured[0]
            outcome, _ = rt.replay_engine.replay(snap, seed=config.get("seed", 42))
            store.save(outcome.run_id, "run_snapshot", snap.content_hash)
            store.save(outcome.run_id, "run_adapter", config.get("adapter", "synthetic"))
            export = data / f"{outcome.run_id}.jsonl"
            store.export_jsonl(outcome.run_id, export)
            print(
                json.dumps(
                    {
                        "run_id": outcome.run_id,
                        "snapshot_id": snap.snapshot_id,
                        "trace": str(export),
                        "metrics": outcome.metrics,
                    },
                    indent=2,
                )
            )
        else:
            if args.resume_id:
                previous = ExperimentResult.model_validate_json(
                    store.load(args.resume_id, "experiment")
                )
                captured = [snapshots.get(h) for h in previous.manifest["snapshot_hashes"]]
            result = rt.experiment(
                captured,
                control=config.get("control", {}),
                treatment=config.get("treatment", {}),
                repetitions=config.get("repetitions", 10),
                metrics=config.get("metrics"),
                design=config.get("design", "paired"),
                seed=config.get("seed", 42),
                workers=config.get("workers", 1),
                confirmatory_metrics=config.get("confirmatory_metrics"),
                resume_id=args.resume_id,
            )
            report = rt.estimate_effects(result)
            for suffix, content in [
                ("json", json.dumps(report, indent=2)),
                ("md", markdown_report(report)),
            ]:
                (data / f"{result.experiment_id}.{suffix}").write_text(content)
            print(
                json.dumps(
                    {
                        "experiment_id": result.experiment_id,
                        "records": len(result.records),
                        "report": str(data / f"{result.experiment_id}.md"),
                    },
                    indent=2,
                )
            )
    elif args.command == "snapshot":
        snap = snapshots.get(store.load(args.run_id, "run_snapshot"))
        print(snap.model_dump_json(by_alias=True, indent=2))
    elif args.command == "replay":
        try:
            content_hash = store.load(args.snapshot_id, "snapshot")
        except KeyError:
            content_hash = args.snapshot_id
        snap = snapshots.get(content_hash)
        adapter_name = (
            "langgraph" if "langgraph" in snap.agent_state else snap.agent_state["benchmark"]
        )
        outcome, diagnostics = runtime(adapter_name).replay_engine.replay(
            snap, ReplayPolicy(args.mode), recorded_run_id=args.recorded_run_id
        )
        print(json.dumps({"outcome": outcome.model_dump(), "diagnostics": diagnostics}, indent=2))
    elif args.command == "report":
        report = json.loads(store.load(args.experiment_id + ":report", "report"))
        print(
            markdown_report(report) if args.format == "markdown" else json.dumps(report, indent=2)
        )
    elif args.command == "benchmark":
        if args.suite == "synthetic":
            report = synthetic_benchmark(simulations=args.simulations, seed=args.seed)
        elif args.suite == "research":
            from causal_eval.research import compare_baselines

            report = compare_baselines(runtime("synthetic"), seed=args.seed)
        else:
            rt = runtime(args.suite)
            captured = [rt.capture({"id": str(i), "query_id": i % 12}) for i in range(24)]
            interventions: dict[str, dict] = {
                "retrieval": {"retrieval.strategy": "reverse"},
                "tool": {"tool.selection": "reliable"},
                "memory": {"memory.enabled": False},
            }
            result = rt.experiment(
                captured,
                {},
                interventions[args.suite],
                repetitions=3,
                seed=args.seed,
                metrics=["task_quality", "token_usage"],
            )
            report = rt.estimate_effects(result)
        output = data / f"benchmark-{args.suite}.json"
        output.write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
