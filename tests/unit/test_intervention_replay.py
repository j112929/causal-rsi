import pytest

from causal_eval.core.exceptions import InterventionError, ReplayError
from causal_eval.core.schemas import InterventionSpec
from causal_eval.intervention.engine import InterventionEngine
from causal_eval.replay.environment import MockEnvironment
from causal_eval.replay.policy import ReplayPolicy, invalidated_events


def test_intervention_isolated_and_verifiable(runtime):
    snap = runtime.capture({"id": "a"})
    spec = InterventionSpec(target="retrieval.top_k", value=10, checkpoint_id=snap.checkpoint_id)
    config, provenance = InterventionEngine().apply(snap, [spec])
    assert config["retrieval"]["top_k"] == 10
    assert provenance[0]["before"] == 3 and provenance[0]["after"] == 10
    assert snap.execution_config["retrieval"]["top_k"] == 3
    assert config["memory"] == snap.execution_config["memory"]


@pytest.mark.parametrize(
    "target,value,boundary",
    [
        ("missing", 1, "before_retrieval"),
        ("retrieval.top_k", True, "before_retrieval"),
        ("retrieval.top_k", 0, "before_retrieval"),
        ("retrieval.top_k", 10, "after_retrieval"),
        ("tool.selection", "unknown", "before_retrieval"),
    ],
)
def test_invalid_interventions(runtime, target, value, boundary):
    snap = runtime.capture({"id": "a"})
    with pytest.raises(InterventionError):
        InterventionEngine().apply(
            snap, [InterventionSpec(target=target, value=value, checkpoint_id=boundary)]
        )


@pytest.mark.parametrize(
    "operator,value,expected", [("disable", None, False), ("enable", None, True)]
)
def test_boolean_operators(runtime, operator, value, expected):
    snap = runtime.capture({})
    config, _ = InterventionEngine().apply(
        snap,
        [
            InterventionSpec(
                target="memory.enabled",
                operator=operator,
                value=value,
                checkpoint_id=snap.checkpoint_id,
            )
        ],
    )
    assert config["memory"]["enabled"] is expected


def test_replay_modes_and_invalidation(runtime):
    snap = runtime.capture({"id": "a", "noise": 0})
    a, _ = runtime.replay_engine.replay(snap, seed=5)
    b, _ = runtime.replay_engine.replay(snap, seed=5)
    assert {k: v for k, v in a.metrics.items() if k != "latency"} == {
        k: v for k, v in b.metrics.items() if k != "latency"
    }
    historical, diagnostics = runtime.replay_engine.replay(
        snap, ReplayPolicy("recorded"), recorded_run_id=a.run_id
    )
    assert historical.metrics == a.metrics and not diagnostics["recomputed"]
    spec = InterventionSpec(target="retrieval.top_k", value=10, checkpoint_id=snap.checkpoint_id)
    changed, diag = runtime.replay_engine.replay(snap, ReplayPolicy("intervention"), [spec], seed=5)
    assert changed.metrics["task_quality"] > a.metrics["task_quality"]
    assert diag["recomputed"]
    events = runtime.trace_store.events(a.run_id)
    invalid = invalidated_events(events, {"retriever"})
    assert events[-1].event_id in invalid and events[0].event_id not in invalid
    with pytest.raises(ReplayError):
        runtime.replay_engine.replay(snap, ReplayPolicy("recorded"), [spec])


def test_mock_tool_arguments_not_silently_reused():
    env = MockEnvironment({'tool:{"x":1}': {"answer": 2}})
    assert env.fork().invoke("tool", {"x": 1}) == {"answer": 2}
    with pytest.raises(ReplayError):
        env.invoke("tool", {"x": 2})


def test_external_side_effects_disabled(runtime):
    snap = runtime.capture({})
    snap.environment_state["isolated"] = False
    snap = runtime.snapshots.store.put(snap)
    with pytest.raises(ReplayError):
        runtime.replay_engine.replay(snap)


def test_parameter_override_and_substitution(runtime):
    snap = runtime.capture({})
    engine = InterventionEngine()
    config, _ = engine.apply(
        snap,
        [
            InterventionSpec(
                target="retrieval",
                operator="parameter_override",
                value={"top_k": 8},
                checkpoint_id=snap.checkpoint_id,
            )
        ],
    )
    assert config["retrieval"]["top_k"] == 8
    assert config["retrieval"]["strategy"] == "ranked"
    config, _ = engine.apply(
        snap,
        [
            InterventionSpec(
                target="tool.selection",
                operator="component_substitution",
                value="reliable",
                checkpoint_id=snap.checkpoint_id,
            )
        ],
    )
    assert config["tool"]["selection"] == "reliable"
    with pytest.raises(InterventionError):
        engine.apply(
            snap,
            [
                InterventionSpec(
                    target="retrieval",
                    operator="parameter_override",
                    value={"unknown": 8},
                    checkpoint_id=snap.checkpoint_id,
                )
            ],
        )
