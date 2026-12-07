import pytest

from causal_eval import CausalEvaluationRuntime
from causal_eval.adapters.langgraph import offline_rag_adapter
from causal_eval.core.schemas import InterventionSpec
from causal_eval.replay.policy import ReplayPolicy


def test_end_to_end_parallel_and_resumption(runtime):
    snapshots = [runtime.capture({"id": str(i), "noise": 0.05}) for i in range(6)]
    options = {
        "snapshot": snapshots,
        "control": {"retrieval.top_k": 3},
        "treatment": {"retrieval.top_k": 10},
        "repetitions": 3,
        "metrics": ["task_quality", "token_usage"],
        "workers": 3,
        "seed": 42,
    }
    result = runtime.experiment(**options)
    assert len(result.records) == 36
    assert all(r["status"] == "complete" for r in result.records)
    report = runtime.estimate_effects(result)
    assert report["estimates"][0]["effect"] == pytest.approx(0.21)
    assert report["estimates"][0]["diagnostics"]["task_clusters"] == 6
    resumed = runtime.experiment(**options, resume_id=result.experiment_id)
    assert len(resumed.records) == len(result.records)
    assert {r["outcome"]["run_id"] for r in resumed.records} == {
        r["outcome"]["run_id"] for r in result.records
    }
    with pytest.raises(ValueError):
        runtime.experiment(**{**options, "seed": 43}, resume_id=result.experiment_id)


def test_independent_assignment(runtime):
    snapshots = [runtime.capture({"id": str(i)}) for i in range(4)]
    result = runtime.experiment(
        snapshots, {}, {"retrieval.top_k": 10}, repetitions=4, design="independent"
    )
    assert len([r for r in result.records if r["arm"] == "control"]) == 16
    report = runtime.estimate_effects(result)
    assert report["estimates"][0]["effect"] > 0


def test_one_task_does_not_claim_task_population_uncertainty(runtime):
    result = runtime.experiment(
        runtime.capture({"id": "only"}), {}, {"retrieval.top_k": 10}, repetitions=5
    )
    report = runtime.estimate_effects(result)
    assert "One task cluster" in report["estimates"][0]["unavailable"]


def test_stochastic_replay(runtime):
    snap = runtime.capture({"noise": 0.5})
    a, _ = runtime.replay_engine.replay(snap, seed=1)
    b, _ = runtime.replay_engine.replay(snap, seed=2)
    assert a.metrics["task_quality"] != b.metrics["task_quality"]


def test_langgraph_portable_checkpoint(runtime):
    runtime = CausalEvaluationRuntime(
        offline_rag_adapter(), runtime.trace_store, runtime.snapshots.store
    )
    snap = runtime.capture({"id": "rag", "query_id": 2})
    a, _ = runtime.replay_engine.replay(snap, seed=5)
    spec = InterventionSpec(
        target="retrieval.strategy", value="reverse", checkpoint_id=snap.checkpoint_id
    )
    b, _ = runtime.replay_engine.replay(snap, ReplayPolicy("intervention"), [spec], seed=5)
    c, _ = runtime.replay_engine.replay(snap, seed=5)
    assert a.metrics["task_success"] == c.metrics["task_success"] == 1
    assert b.metrics["task_success"] == 0
    assert runtime.snapshots.restore(snap).agent_state["langgraph"] == snap.agent_state["langgraph"]


def test_execution_failure_persisted_and_retried(runtime):
    original = runtime.adapter.run

    def fail(*args, **kwargs):
        raise RuntimeError("controlled failure")

    runtime.adapter.run = fail
    snapshots = [runtime.capture({"id": str(i)}) for i in range(2)]
    options = {
        "snapshot": snapshots,
        "control": {},
        "treatment": {"retrieval.top_k": 10},
        "repetitions": 2,
    }
    result = runtime.experiment(**options)
    assert all(record["status"] == "failed" for record in result.records)
    assert runtime.estimate_effects(result)["failures"] == 8
    runtime.adapter.run = original
    resumed = runtime.experiment(**options, resume_id=result.experiment_id)
    assert len(resumed.records) == 8
    assert all(record["status"] == "complete" for record in resumed.records)
    runtime.estimate_effects(resumed)
    assert '"manifest"' in runtime.export_evidence(resumed.experiment_id)


def test_research_baselines_and_offline_benchmarks(runtime):
    from causal_eval.adapters.mock import MockAdapter
    from causal_eval.research import compare_baselines

    report = compare_baselines(runtime, tasks=2, repetitions=2)
    assert report["baselines"]["snapshot_intervention"]["absolute_error"] < 1e-10
    assert report["baselines"]["naive_trace_replay"]["absolute_error"] == 0.21
    assert report["failure_attribution"]["correct"]
    for suite in ["retrieval", "tool", "memory"]:
        runtime.adapter = MockAdapter(suite)
        runtime.replay_engine.adapter = runtime.adapter
        snap = runtime.capture({"id": suite})
        outcome, _ = runtime.replay_engine.replay(snap, seed=42)
        assert "task_quality" in outcome.metrics
