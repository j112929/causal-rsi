import json
from copy import deepcopy
from pathlib import Path

import pytest
from paper_research.numeric import NumericAgent, NumericFixture, calculate
from paper_research.runner import run

from causal_eval.pilot.ledger import Ledger
from causal_eval.snapshot.store import SnapshotStore


def test_calculator_is_safe_and_intervention_changes_output():
    assert calculate("10/3", 2)["value"] == "3.33"
    assert calculate("10/3", 8)["value"] == "3.33333333"
    assert calculate("0.1+0.2", 8)["value"] == "0.30000000"
    for expr in ["__import__('os')", "2**100", "1/0", "1e100", "(1).__class__"]:
        with pytest.raises((ValueError, SyntaxError, ZeroDivisionError)):
            calculate(expr, 2)


def test_numeric_restore_branch_isolation_and_reexecutes_tool(tmp_path):
    ledger = Ledger(tmp_path / "l.sqlite", {"test": 1}, 1)
    store = SnapshotStore(tmp_path / "snapshots")
    agent = NumericAgent(NumericFixture(), ledger, store, {"v": 1})
    initial = agent.initial(
        {"id": "test", "question": "Compute a ratio", "answer": "DO_NOT_PASS_GOLD"}, 1
    )
    assert "DO_NOT_PASS_GOLD" not in str(initial)
    state = agent.advance(initial, "prefix", stop=2)
    before = deepcopy(state)
    ref = agent.capture(state, "after_expression", "prefix")
    a = agent.advance(agent.restore(ref, "a", "after_expression"), "a", digits=2)
    b = agent.advance(agent.restore(ref, "b", "after_expression"), "b", digits=8)
    assert state == before and a["messages"] != b["messages"]
    assert len([e for e in ledger.events() if e["kind"] == "calculator"]) == 2
    assert agent.restore(ref, "again", "after_expression") == before
    agent.versions = {"v": 2}
    with pytest.raises(ValueError):
        agent.restore(ref, "bad", "after_expression")


def test_numeric_three_valid_baselines_and_dedup(tmp_path):
    a = run("numeric", "smoke", tmp_path / "study")
    b = run("numeric", "smoke", tmp_path / "study")
    assert a["complete_panel"] and b["calls"] == 0 and a["model_events_fixture_only"] == 28
    assert len(b["invocations"]) == 2 and b["invocations"][-1]["processed_jobs"] == 0
    assert b["wall_seconds_all_invocations"] >= a["wall_seconds_all_invocations"]
    assert b["wall_seconds_active_invocations"] == a["wall_seconds_active_invocations"]
    jobs = [json.loads(x) for x in (tmp_path / "study/raw/runs.jsonl").read_text().splitlines()]
    assert {j["method"] for j in jobs} == {"full", "ordinary", "framework"}
    assert all(j["status"] == "complete" for j in jobs)
    events = [json.loads(x) for x in (tmp_path / "study/raw/events.jsonl").read_text().splitlines()]
    assert len([e for e in events if e["kind"] == "calculator"]) == 12
    for method in ["ordinary", "framework"]:
        assert len([j for j in jobs if j["method"] == method and j["kind"] == "prefix"]) == 2
        assert len([j for j in jobs if j["method"] == method and j["kind"] == "answer"]) == 4


def test_no_paid_or_unqualified_confirmation_calls(tmp_path):
    with pytest.raises(PermissionError):
        run("numeric", "smoke", tmp_path / "real", backend="real")
    with pytest.raises(PermissionError):
        run("qa", "confirmation", tmp_path / "blocked", backend="real", approved=True, budget=100)


def test_heldout_lists_disjoint_and_no_precision_guarantee():
    data = json.loads(Path("data/paper-study-v1/qa.json").read_text())["cohorts"]
    old = set(json.loads(Path("data/paper-study-v1/manifest.json").read_text())["excluded_qa_ids"])
    groups = [{q["id"] for q in rows} for rows in data.values()]
    assert not any(g & old for g in groups)
    assert all(not a & b for i, a in enumerate(groups) for b in groups[i + 1 :])
    assert (
        json.loads(Path("configs/paper-study-v1/design.json").read_text())["confirmation_N"] is None
    )


def test_full_factorial_and_observed_incremental_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "paper_research.runner.load_tasks",
        lambda workflow, phase: [
            {"id": "unit-factorial", "question": "Use arithmetic", "answer": "3.33"}
        ],
    )
    result = run("numeric", "design", tmp_path / "factorial")
    assert result["complete_panel"] and result["failed"] == result["blocked"] == 0
    assert result["model_events_fixture_only"] == 432
    jobs = [json.loads(x) for x in (tmp_path / "factorial/raw/runs.jsonl").read_text().splitlines()]
    warm = [j for j in jobs if j["cost_scope"] == "reuse_increment"]
    assert len(warm) == 48 and all(j["kind"] == "answer" for j in warm)
    assert {j["cell"]["checkpoint"] for j in jobs} == {"after_plan", "after_expression"}
    assert {len(j["cell"]["candidates"]) for j in jobs} == {2, 4}
    assert {j["cell"]["repetitions"] for j in jobs} == {1, 3}
