import json
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import distributions
from pathlib import Path
from typing import Any, Literal

from causal_eval.core.schemas import AgentSnapshot, ExperimentResult, InterventionSpec, new_id
from causal_eval.experiment.assignment import assignments
from causal_eval.experiment.report import estimate_result
from causal_eval.replay.engine import ReplayEngine
from causal_eval.replay.policy import ReplayPolicy
from causal_eval.snapshot.manager import SnapshotManager
from causal_eval.snapshot.serializer import StateSerializer
from causal_eval.trace.recorder import TraceRecorder

METRICS = {
    "task_success",
    "task_quality",
    "latency",
    "token_usage",
    "execution_cost",
    "tool_call_count",
    "failure_rate",
}


class CausalEvaluationRuntime:
    def __init__(self, adapter: Any, trace_store: Any, snapshot_store: Any):
        self.adapter, self.trace_store = adapter, trace_store
        self.snapshots = SnapshotManager(snapshot_store)
        self.recorder = TraceRecorder(trace_store)
        self.replay_engine = ReplayEngine(adapter, self.snapshots, self.recorder)

    def capture(self, task: dict, checkpoint: str = "before_retrieval") -> AgentSnapshot:
        snap = self.snapshots.capture(self.adapter, task, checkpoint)
        self.trace_store.save(snap.snapshot_id, "snapshot", snap.content_hash)
        return snap

    def experiment(
        self,
        snapshot: AgentSnapshot | list[AgentSnapshot],
        control: dict,
        treatment: dict,
        repetitions: int = 100,
        metrics: list[str] | None = None,
        design: Literal["paired", "independent"] = "paired",
        seed: int = 42,
        workers: int = 1,
        confirmatory_metrics: list[str] | None = None,
        resume_id: str | None = None,
    ) -> ExperimentResult:
        control, treatment = deepcopy(control), deepcopy(treatment)
        snapshots = snapshot if isinstance(snapshot, list) else [snapshot]
        if not snapshots or workers < 1:
            raise ValueError("Need snapshots and positive worker count")
        metrics = metrics or ["task_quality"]
        if not set(metrics) <= METRICS:
            raise ValueError("Unknown metric")
        confirmed = confirmatory_metrics if confirmatory_metrics is not None else metrics[:1]
        if not set(confirmed) <= set(metrics):
            raise ValueError("Confirmatory metrics must be measured")
        snapshots = [self.snapshots.restore(s) for s in snapshots]
        # Validate all interventions before scheduling any execution.
        specs_by_arm: dict[str, list[list[InterventionSpec]]] = {}
        for arm, config in [("control", control), ("treatment", treatment)]:
            specs_by_arm[arm] = []
            for snap in snapshots:
                specs = [
                    InterventionSpec(target=k, value=v, checkpoint_id=snap.checkpoint_id)
                    for k, v in config.items()
                ]
                self.replay_engine.interventions.apply(snap, specs)
                specs_by_arm[arm].append(specs)
        try:
            git_commit = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                stderr=subprocess.DEVNULL,
                text=True,
                cwd=Path(__file__).resolve().parents[3],
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            git_commit = None
        manifest = {
            "adapter": self.adapter.name,
            "snapshot_hashes": [s.content_hash for s in snapshots],
            "control": control,
            "treatment": treatment,
            "repetitions": repetitions,
            "metrics": metrics,
            "confirmatory_metrics": confirmed,
            "seed": seed,
            "design": design,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "git_commit": git_commit,
            "source_hash": sha256(
                b"".join(
                    p.read_bytes()
                    for p in sorted(Path(__file__).resolve().parents[1].rglob("*.py"))
                )
            ).hexdigest(),
            "dependencies": {d.metadata["Name"]: d.version for d in distributions()},
            "dataset_hash": sha256(
                StateSerializer.dumps([s.environment_state for s in snapshots])
            ).hexdigest(),
            "model_versions": [s.model_config_data for s in snapshots],
            "environment": {
                "isolated": all(s.environment_state.get("isolated", False) for s in snapshots),
                "workers": workers,
            },
            "assignment": "randomized arm order; shared seed within pairs"
            if design == "paired"
            else "balanced randomized independent arms",
            "estimand": "run-weighted average effect across sampled task clusters",
        }
        fingerprint = sha256(StateSerializer.dumps(manifest)).hexdigest()
        manifest["fingerprint"] = fingerprint
        if resume_id:
            result = ExperimentResult.model_validate_json(
                self.trace_store.load(resume_id, "experiment")
            )
            if result.manifest["fingerprint"] != fingerprint:
                raise ValueError("Cannot resume with a different experiment manifest")
        else:
            result = ExperimentResult(
                design=design,
                manifest=manifest,
                limitations=sorted({x for s in snapshots for x in s.limitations}),
            )
        completed = {
            (r["task_index"], r["local_unit"], r["arm"])
            for r in result.records
            if r["status"] == "complete"
        }
        # Failed records are retried on resume and replaced by the new result.
        result.records = [r for r in result.records if r["status"] == "complete"]
        jobs = []
        for task_index, snap in enumerate(snapshots):
            for unit, arm, run_seed in assignments(design, repetitions, seed + task_index):
                if (task_index, unit, arm) not in completed:
                    jobs.append((task_index, unit, arm, run_seed))

        def execute(job: tuple) -> dict:
            task_index, unit, arm, run_seed = job
            snap = snapshots[task_index]
            task_id = str(
                snap.agent_state["task"].get(
                    "id", sha256(StateSerializer.dumps(snap.agent_state["task"])).hexdigest()
                )
            )
            execution_run_id = new_id()
            record = {
                "run_id": execution_run_id,
                "task_index": task_index,
                "task_id": task_id,
                "unit": task_index * repetitions * 2 + unit,
                "local_unit": unit,
                "arm": arm,
                "seed": run_seed,
            }
            try:
                outcome, diagnostics = self.replay_engine.replay(
                    snap,
                    ReplayPolicy("intervention"),
                    specs_by_arm[arm][task_index],
                    seed=run_seed,
                    run_id=execution_run_id,
                )
                record.update(
                    status="complete", outcome=outcome.model_dump(), diagnostics=diagnostics
                )
            except Exception as exc:  # noqa: BLE001 - persist adapter failures for review
                message = f"{type(exc).__name__}: {exc}"
                self.recorder.record(
                    execution_run_id, "error", "experiment_runner", output={"error": message}
                )
                record.update(status="failed", error=message)
            return record

        # Persist before and after each completed job; uncommitted jobs may rerun after a crash.
        self.trace_store.save(result.experiment_id, "experiment", result.model_dump_json())
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for record in pool.map(execute, jobs):
                result.records.append(record)
                self.trace_store.save(result.experiment_id, "experiment", result.model_dump_json())
        return result

    def export_evidence(self, experiment_id: str) -> str:
        return self.trace_store.load(experiment_id + ":report", "report")

    def estimate_effects(self, result: ExperimentResult) -> dict:
        report = estimate_result(result)
        self.trace_store.save(result.experiment_id + ":report", "report", json.dumps(report))
        return report


ExperimentRunner = CausalEvaluationRuntime
