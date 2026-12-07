from time import perf_counter, time_ns
from typing import Any

from causal_eval.benchmarks import synthetic_benchmark
from causal_eval.core.schemas import InterventionSpec, TraceEvent, new_id
from causal_eval.estimation.ate import estimate_ate
from causal_eval.replay.policy import ReplayPolicy
from causal_eval.trace.recorder import TraceRecorder


def compare_baselines(runtime: Any, tasks: int = 20, repetitions: int = 2, seed: int = 42) -> dict:
    """Execute five baselines on a supplied synthetic MockAdapter runtime.

    Full-run capture and snapshot replay use the same paired seeds. The mock has no
    expensive prefix; this deliberately does not manufacture snapshot cost savings.
    """
    if runtime.adapter.name != "mock-v1" or runtime.adapter.benchmark != "synthetic":
        raise ValueError("Research comparison requires the synthetic mock runtime")
    if tasks < 2 or repetitions < 2:
        raise ValueError("Need at least two tasks and repetitions")
    task_data = [{"id": str(i), "difficulty": i / tasks, "noise": 0.05} for i in range(tasks)]
    snapshots = [runtime.capture(task) for task in task_data]
    baselines = {}
    started = perf_counter()
    standard = [runtime.replay_engine.replay(s, seed=seed + i)[0] for i, s in enumerate(snapshots)]
    baselines["end_to_end_evaluation"] = {
        "mean_quality": sum(o.metrics["task_quality"] for o in standard) / tasks,
        "effect": None,
        "reason": "One arm does not identify a causal contrast",
        "wall_seconds": perf_counter() - started,
        "executed_runs": tasks,
    }
    for name in [
        "full_run_ab",
        "naive_trace_replay",
        "one_component_ablation",
        "snapshot_intervention",
    ]:
        start = perf_counter()
        controls, treatments, clusters, token_cost = [], [], [], 0.0
        trace_runs = []
        for i, original in enumerate(snapshots):
            for repetition in range(repetitions):
                run_seed = seed + i * 1000 + repetition
                control_snap = runtime.capture(task_data[i]) if name == "full_run_ab" else original
                control, _ = runtime.replay_engine.replay(control_snap, seed=run_seed)
                trace_runs.append(control.run_id)
                treatment_snap = (
                    runtime.capture(task_data[i]) if name == "full_run_ab" else original
                )
                if name == "naive_trace_replay":
                    # Intentional invalid comparator: historical output is reused as if treated.
                    treatment, _ = runtime.replay_engine.replay(
                        treatment_snap, ReplayPolicy("recorded"), recorded_run_id=control.run_id
                    )
                else:
                    k = 1 if name == "one_component_ablation" else 10
                    spec = InterventionSpec(
                        target="retrieval.top_k",
                        value=k,
                        checkpoint_id=treatment_snap.checkpoint_id,
                    )
                    treatment, _ = runtime.replay_engine.replay(
                        treatment_snap, ReplayPolicy("intervention"), [spec], seed=run_seed
                    )
                    token_cost += treatment.metrics["token_usage"]
                token_cost += control.metrics["token_usage"]
                trace_runs.append(treatment.run_id)
                controls.append(control.metrics["task_quality"])
                treatments.append(treatment.metrics["task_quality"])
                clusters.append(str(i))
        estimate = estimate_ate(controls, treatments, clusters=clusters, seed=seed)
        truth = -0.06 if name == "one_component_ablation" else 0.21
        events = [e for run in trace_runs for e in runtime.trace_store.events(run)]
        baselines[name] = {
            "estimate": estimate.model_dump(),
            "ground_truth": truth,
            "absolute_error": abs(estimate.effect - truth),
            "wall_seconds": perf_counter() - start,
            "executed_runs": tasks * repetitions * (1 if name == "naive_trace_replay" else 2),
            "generated_token_usage": token_cost,
            "recorded_trace_events": len(events),
            "same_estimand": name != "one_component_ablation",
            "causally_valid": name != "naive_trace_replay",
        }
    attribution = {}
    for mechanism, intervention in [
        ("retrieval", {"retrieval.top_k": 10}),
        ("tool", {"tool.selection": "reliable"}),
        ("memory", {"memory.enabled": False}),
    ]:
        deterministic = [runtime.capture({**task, "noise": 0.0}) for task in task_data]
        result = runtime.experiment(
            deterministic, {}, intervention, repetitions=repetitions, seed=seed
        )
        attribution[mechanism] = runtime.estimate_effects(result)["estimates"][0]["effect"]
    selected = max(attribution, key=lambda k: abs(attribution[k]))

    class MemoryRecorder(TraceRecorder):
        def record(self, run_id: str, event_type: Any, component: str, **kwargs: Any) -> TraceEvent:
            return TraceEvent(
                run_id=run_id,
                event_type=event_type,
                component=component,
                timestamp_ns=time_ns(),
                **self.redact(kwargs),
            )

    memory_recorder = MemoryRecorder(runtime.trace_store)
    timings: dict[str, list[float]] = {"sqlite_otel": [], "schema_only": []}
    for index in range(20):
        for label in (
            ["sqlite_otel", "schema_only"] if index % 2 else ["schema_only", "sqlite_otel"]
        ):
            recorder = runtime.recorder if label == "sqlite_otel" else memory_recorder
            begin = perf_counter()
            runtime.adapter.run(
                snapshots[0], snapshots[0].execution_config, seed + index, recorder, new_id()
            )
            timings[label].append(perf_counter() - begin)
    overhead = {
        label + "_mean_seconds": sum(values) / len(values) for label, values in timings.items()
    }
    overhead["additional_seconds_per_run"] = (
        overhead["sqlite_otel_mean_seconds"] - overhead["schema_only_mean_seconds"]
    )
    sweeps = {
        str(n): synthetic_benchmark(
            simulations=30, tasks=n, repetitions=repetitions, seed=seed, bootstrap_samples=300
        )["scenarios"]
        for n in [20, 60, 120]
    }
    return {
        "runtime_overhead": {
            **overhead,
            "trials_per_mode": 20,
            "comparison": "SQLite + configured OpenTelemetry versus schema validation only",
        },
        "power_sample_size_sweep": sweeps,
        "seed": seed,
        "tasks": tasks,
        "repetitions": repetitions,
        "baselines": baselines,
        "failure_attribution": {
            "mechanism_effects": attribution,
            "selected": selected,
            "ground_truth": "retrieval",
            "correct": selected == "retrieval",
        },
        "hypotheses": {
            "H1": "No expected benefit: this mock has no expensive pre-checkpoint work",
            "H2": "Compare invalid stale replay error with recomputed intervention error",
            "H3": "Attribution checked only for the synthetic quality mechanism",
        },
        "limitations": [
            "Full-run A/B uses paired seeds for a fair reproducibility comparison",
            "Ablation changes a different estimand and is reported separately",
            "Wall time includes instrumentation and SQLite overhead; no model-provider cost measured",
            "Power and sample-size sweeps use 30 simulations per setting and have Monte Carlo error",
            "Naive trace reuse is intentionally invalid and never used by the runtime experiment path",
        ],
    }
