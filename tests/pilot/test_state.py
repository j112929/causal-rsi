import json
from copy import deepcopy

import pytest

from causal_eval.pilot.analysis import cost_report
from causal_eval.pilot.config import CHECKPOINTS, digest
from causal_eval.pilot.data import score


def test_schedule_fixed_counts_and_randomized_arms(pilot):
    schedule = pilot.schedule("main")
    assert len(schedule) == 1350
    assert sum(r["method"] == "prefix" for r in schedule) == 150
    assert sum(r["method"] == "full" for r in schedule) == 300
    for q in pilot.questions:
        full = [r for r in schedule if r["task_id"] == q["id"] and r["method"] == "full"]
        assert [r["arm"] for r in full].count("A") == 3
        assert [r["arm"] for r in full].count("B") == 3
    assert len({json.dumps(r, sort_keys=True) for r in schedule}) == 1350


def test_three_boundaries_normal_restore_and_only_final_k(pilot):
    q = pilot.questions[0]
    prefix = pilot.prefixes("recovery", q, 0)
    for cp in CHECKPOINTS:
        state = prefix["boundary_states"][cp]
        original = digest(state)
        restored = pilot.agent.restore(prefix["snapshots"][cp], prefix["run_id"], cp)
        assert digest(restored) == original
        a = pilot.agent.advance(state, "normal-" + cp, "A")
        b = pilot.agent.advance(restored, "restored-" + cp, "A")
        assert digest(a) == digest(b)
        restored["messages"][0]["content"] = "fork mutation"
        assert (
            digest(pilot.agent.restore(prefix["snapshots"][cp], prefix["run_id"], cp)) == original
        )
    for arm in ["A", "B"]:
        state = pilot.agent.restore(prefix["snapshots"]["after_plan"], "arm" + arm, "after_plan")
        pilot.agent.advance(state, "arm" + arm, arm)
    events = {
        a: [e for e in pilot.ledger.events("arm" + a) if e["kind"] == "retrieval"]
        for a in ["A", "B"]
    }
    assert events["A"][0]["top_k"] == events["B"][0]["top_k"] == 3
    assert events["A"][0]["documents"] == events["B"][0]["documents"]
    assert events["A"][1]["query"] == events["B"][1]["query"]
    assert events["A"][1]["top_k"] == 3 and events["B"][1]["top_k"] == 8
    assert events["A"][1]["documents"] == events["B"][1]["documents"][:3]
    for state in prefix["boundary_states"].values():
        assert "answer" not in state["task"] and "supporting_facts" not in state["task"]
        assert "retrieval_final" in state["pending_steps"]


def test_resume_dedup_and_cost_allocation(pilot):
    questions = pilot.questions[:2]
    pilot.full("main", questions)
    pilot.branches("main", questions)
    jobs_before = deepcopy(pilot.ledger.jobs())
    events_before = len(pilot.ledger.events())
    pilot.full("main", questions)
    pilot.branches("main", questions)
    assert pilot.ledger.jobs() == jobs_before
    assert len(pilot.ledger.events()) == events_before
    costs = cost_report(pilot.ledger)
    assert sum(
        v["first_campaign_allocated_usd"] for v in costs["by_checkpoint"].values()
    ) == pytest.approx(costs["snapshot_first_campaign"]["usd"])
    assert costs["common_prefix_once"]["model_calls"] == 12
    assert costs["snapshot_first_campaign"]["model_calls"] == 72
    assert costs["full"]["model_calls"] == 36
    assert costs["common_prefix_once"]["snapshot_bytes"] > 0


def test_late_prefix_failure_preserves_earlier_reach(pilot):
    original = pilot.model.complete

    def failing(messages, stage, *args):
        if stage == "read":
            raise RuntimeError("controlled read failure")
        return original(messages, stage, *args)

    pilot.model.complete = failing
    prefix = pilot.prefixes("main", pilot.questions[0], 0)
    assert prefix["status"] == "failed"
    assert prefix["reached"] == {"after_plan": True, "after_retrieval1": True, "after_read": False}
    pilot.model.complete = original
    pilot.branches("main", pilot.questions[:1], prefix_count=1)
    rows = pilot.ledger.jobs("main")
    assert all(r["status"] == "blocked" for r in rows if r["method"] == "after_read")
    assert all(r["status"] == "complete" for r in rows if r["method"] == "after_plan")
    assert pilot.ledger.job(prefix["run_id"])["status"] == "failed"


def test_normal_continuation_reconstructed_without_snapshot_substitute(pilot):
    prefix = pilot.prefixes("recovery", pilot.questions[0], 0)
    pilot.live_boundaries.clear()  # Simulate loss of the genuine in-memory branch.
    pilot.branches("recovery", pilot.questions[:1], 1, recovery=True)
    normal = [r for r in pilot.ledger.jobs() if r["kind"] == "normal"]
    assert len(normal) == 3 and all(r["status"] == "complete" for r in normal)
    assert all(
        r["normal_source"] == "reconstructed_from_exact_unaffected_prefix_calls" for r in normal
    )
    assert any(
        e["kind"] == "prefix_reconstruction" and not e["snapshot_state_used"]
        for e in pilot.ledger.events()
    )
    assert pilot.ledger.job(prefix["run_id"])["status"] == "complete"


def test_corrupt_snapshot_wrong_provenance_and_stage_gates(pilot):
    prefix = pilot.prefixes("smoke", pilot.questions[0], 0)
    ref = prefix["snapshots"]["after_plan"]
    snap = pilot.agent.snapshots.get(ref)
    snap.environment_state["versions"]["source"] = "wrong"
    changed = pilot.agent.snapshots.put(snap)
    with pytest.raises(ValueError, match="provenance"):
        pilot.agent.restore(changed.content_hash, "bad", "after_plan")
    pilot.real = True
    with pytest.raises(ValueError, match="smoke stage"):
        pilot.run("recovery")
    pilot.real = False


@pytest.mark.parametrize(
    "raw,gold,expected",
    [
        (' {"answer":"The United States."}', "United States", 1),
        ('{"answer":"no"}', "yes", 0),
        ("not json", "not json", 0),
        ('{"answer":8}', "8", 0),
    ],
)
def test_public_exact_match_scoring(raw, gold, expected):
    assert score(raw, gold)["correct"] == expected


def test_export_only_reanalysis_and_incomplete_panel_not_estimated(pilot, tmp_path):
    from causal_eval.pilot.analysis import analyze, cost_report
    from causal_eval.pilot.ledger import RecordedLedger

    pilot.full("main", pilot.questions[:1])
    pilot.branches("main", pilot.questions[:1], 1)
    directory = tmp_path / "export"
    pilot.ledger.export(directory)
    saved = RecordedLedger(directory)
    assert cost_report(saved) == cost_report(pilot.ledger)
    report = analyze(saved, tmp_path / "analysis")
    assert report["status"] == "REAL PILOT NOT COMPLETED"
    assert not report["complete_main_panel"]
    assert report["effects"]["methods"] == {}
    assert (tmp_path / "analysis/effect_differences.png").exists()


def test_smoke_budget_matches_executed_workflow(pilot):
    from causal_eval.pilot.budget import budget_estimate

    q = pilot.questions[:2]
    pilot.full("smoke", q, repetitions=2)
    pilot.branches("smoke", q, prefix_count=1)
    actual = sum(e["kind"] == "model" for e in pilot.ledger.events())
    assert len(pilot.ledger.jobs("smoke")) == 18
    assert actual == 36
    assert actual == budget_estimate(pilot.config)["stages"]["smoke"]["calls_without_retries"]
