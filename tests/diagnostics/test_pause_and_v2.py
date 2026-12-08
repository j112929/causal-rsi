import json
from copy import deepcopy
from pathlib import Path

import pytest
from retrieval_diagnostics.evidence import without_read_notes
from retrieval_diagnostics.experiment import analyze, cases, identity, run
from retrieval_diagnostics.v2 import config, input_audit

from causal_eval.pilot.config import PROMPTS, digest
from causal_eval.pilot.ledger import AmbiguousCall


def plan_for(archive, tmp_path, v2=False):
    c = config() if v2 else None
    plan = tmp_path / "plan"
    plan.mkdir()
    rows = list(cases(archive, 1, study=c))
    (plan / "manifest.json").write_text(json.dumps(identity(archive, c)))
    (plan / "cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return plan, rows, c


def metered_fixture(_self, messages, stage, seed, job, ledger):
    key = digest([job, "mock-metering"])
    prior = ledger.call(key)
    if prior:
        if prior["status"] == "complete":
            return prior["raw_answer"]
        raise AmbiguousCall("Unknown fixture attempt is not reissued")
    payload = {"stage": "answer", "attempt": 1, "real": False, "usage": None}
    ledger.reserve(key, job, 0.1, payload)
    ledger.finish_call(
        key,
        "complete",
        0.1,
        {
            **payload,
            "raw_answer": '{"answer":"fixture"}',
            "usage": {"input_tokens": 100, "output_tokens": 5, "cached_tokens": 0},
            "duration_seconds": 0.001,
        },
    )
    return '{"answer":"fixture"}'


def test_pause_before_first_call_is_not_failure_and_exports(archive, tmp_path, monkeypatch):
    plan, _rows, _ = plan_for(archive, tmp_path)
    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", metered_fixture)
    out = tmp_path / "run"
    result = run(archive, plan, out, budget=0, limit_questions=1)
    assert result["status"] == "paused_budget" and result["calls"] == 0
    jobs = [json.loads(x) for x in (out / "raw/runs.jsonl").read_text().splitlines()]
    assert len(jobs) == 1 and jobs[0]["status"] == "paused_budget"
    assert jobs[0]["wall_seconds"] >= 0 and jobs[0]["pause_reason"]
    assert "grading" not in jobs[0]
    a = analyze(out / "raw", tmp_path / "analysis")
    assert not a["complete_panel"] and a["progress"]["paused_budget"] == 1
    assert a["progress"]["not_started"] == 20 and a["progress"]["failed"] == 0
    assert a["contrasts"] == {} and all(
        g["question_macro"]["correct"] is None for g in a["groups"].values()
    )


def test_partial_pause_then_larger_authorized_cap_resumes_and_dedups(
    archive, tmp_path, monkeypatch
):
    plan, _rows, _ = plan_for(archive, tmp_path)
    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", metered_fixture)
    out = tmp_path / "run"
    run(archive, plan, out, budget=0.15, limit_questions=1)
    first = analyze(out / "raw", tmp_path / "partial")
    assert first["progress"]["completed"] == 1 and first["progress"]["paused_budget"] == 1
    assert first["progress"]["not_started"] == 19
    assert first["usage_cost"]["known_usage_priced_cost_usd"] == pytest.approx(0.1)
    paused = next(
        json.loads(x)
        for x in (out / "raw/runs.jsonl").read_text().splitlines()
        if json.loads(x)["status"] == "paused_budget"
    )
    result = run(archive, plan, out, budget=3, limit_questions=1)
    again = run(archive, plan, out, budget=3, limit_questions=1)
    assert result == again and result["calls"] == 21
    final = analyze(out / "raw", tmp_path / "complete")
    assert final["complete_panel"] and final["progress"]["remaining_nonterminal"] == 0
    jobs = [json.loads(x) for x in (out / "raw/runs.jsonl").read_text().splitlines()]
    resumed = next(j for j in jobs if j["run_id"] == paused["run_id"])
    assert resumed["wall_seconds"] >= paused["wall_seconds"] and resumed["pause_count"] == 1
    calls = [json.loads(x) for x in (out / "raw/calls.jsonl").read_text().splitlines()]
    assert len({c["call_id"] for c in calls}) == 21


def test_legacy_pending_missing_times_and_unknown_usage(archive, tmp_path, monkeypatch):
    plan, _, _ = plan_for(archive, tmp_path)
    out = tmp_path / "run"
    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", metered_fixture)
    run(archive, plan, out, budget=0.15, limit_questions=1)
    path = out / "raw/runs.jsonl"
    jobs = [json.loads(x) for x in path.read_text().splitlines()]
    for j in jobs:
        j.pop("wall_seconds", None)
        j.pop("packing_seconds", None)
        if j["status"] == "paused_budget":
            j["status"] = "pending"
            j.pop("grading", None)
    path.write_text("".join(json.dumps(j) + "\n" for j in jobs))
    callpath = out / "raw/calls.jsonl"
    calls = [json.loads(x) for x in callpath.read_text().splitlines()]
    calls[0]["usage"] = None
    callpath.write_text("".join(json.dumps(c) + "\n" for c in calls))
    a = analyze(out / "raw", tmp_path / "legacy")
    assert not a["complete_panel"] and a["progress"]["pending"] == 1
    assert a["usage_cost"]["unknown_usage_attempts"] == 1
    assert a["usage_cost"]["tokens"]["input_tokens"]["total"] is None
    for g in a["groups"].values():
        if g["local_latency"]["wall_seconds"]["unknown_records"]:
            assert g["local_latency"]["wall_seconds"]["total_seconds"] is None
        assert all(q["correct"] is None for q in g["per_question"])


def test_unknown_paid_attempt_not_reissued_after_interruption(archive, tmp_path, monkeypatch):
    plan, _, _ = plan_for(archive, tmp_path)
    out = tmp_path / "run"

    def interrupted(_self, messages, stage, seed, job, ledger):
        ledger.reserve(digest([job, "mock-metering"]), job, 0.1, {"real": False, "usage": None})
        raise KeyboardInterrupt()

    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(archive, plan, out, budget=3, limit_questions=1)
    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", metered_fixture)
    run(archive, plan, out, budget=3, limit_questions=1)
    calls = [json.loads(x) for x in (out / "raw/calls.jsonl").read_text().splitlines()]
    assert len(calls) == 21 and sum(c["status"] == "reserved" for c in calls) == 1
    a = analyze(out / "raw", tmp_path / "analysis")
    assert a["progress"]["failed"] == 1 and a["usage_cost"]["unknown_usage_attempts"] == 1


@pytest.mark.parametrize(
    "raw",
    [
        '{\n "notes": "a, \\"query\\": noise",\n "query": "A\\u0020B"\n}',
        '{ "query" : "A\\u0020B", "extra": [1,2], "notes" : "xyz" }',
    ],
)
def test_no_notes_preserves_other_messages_and_raw_query(raw):
    history = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": PROMPTS["read"] + " Evidence: x"},
        {"role": "assistant", "content": raw},
    ]
    old = deepcopy(history)
    new = without_read_notes(history)
    assert history == old and new[:-1] == old[:-1]
    assert json.loads(new[-1]["content"]) == {
        k: v for k, v in json.loads(raw).items() if k != "notes"
    }
    assert '"A\\u0020B"' in new[-1]["content"]


def test_v2_prefix_notes_isolation_and_length_audit(archive, tmp_path):
    _plan, rows, _c = plan_for(archive, tmp_path, True)
    assert len(rows) == 24
    groups = {}
    for r in rows:
        groups.setdefault(r["prefix_id"], {})[r["condition"]] = r
    for g in groups.values():
        a, b = g["oracle_history"], g["oracle_no_notes"]
        assert without_read_notes(a["messages"][:-1]) == b["messages"][:-1]
        assert a["messages"][-1] == b["messages"][-1]
        assert a["seed"] == b["seed"] and a["prefix_hash"] == b["prefix_hash"]
        assert b["input_token_estimate"] < a["input_token_estimate"]
    audit = input_audit(rows)
    assert len(audit["records"]) == 24
    assert all(
        "final_evidence_token_estimate" in r and "document_count" in r for r in audit["records"]
    )
    assert "NOT equal" in audit["scope"]


def test_v2_phase_pair_counts_and_visible_error_denominators(archive, tmp_path, monkeypatch):
    plan, rows, c = plan_for(archive, tmp_path, True)
    by_id = {r["run_id"]: r for r in rows}
    # Explicit fixture-only scoring target; no production model reads evaluation labels.
    for r in rows:
        r["evaluation_gold"] = "unit-answer"
    (plan / "cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def complete(_self, messages, stage, seed, job, ledger):
        condition = by_id[job]["condition"]
        return (
            '{"answer":"unit-answer"}'
            if condition in {"oracle_history", "oracle_clean", "original_top8"}
            else '{"answer":"wrong"}'
        )

    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", complete)
    out = tmp_path / "oracle"
    run(archive, plan, out, limit_questions=1, study=c, phase="oracle")
    a = analyze(out / "raw", tmp_path / "analysis")
    assert a["complete_panel"] and a["progress"]["scheduled_tasks"] == 15
    assert a["contrasts"]["oracle_no_notes - oracle_history"] == -1
    assert (
        a["paired_diagnostics"]["oracle_history - original_top3"]["transitions"]["wrong_to_correct"]
        == 3
    )
    visible = a["groups"]["oracle_no_notes"]["visible_support_errors"]["final"]
    assert visible["wrong_completed_answers"] == visible["completed_answer_denominator"] == 3


def test_phase_backend_run_analysis_isolation_and_rebuild(archive, tmp_path):
    plan, _rows, c = plan_for(archive, tmp_path, True)
    shared = tmp_path / "analysis"
    outputs = []
    for phase in ["oracle", "rerank"]:
        out = tmp_path / phase
        run(archive, plan, out, limit_questions=1, study=c, phase=phase)
        a = analyze(out / "raw", shared)
        outputs.append(Path(a["analysis_path"]))
        assert a["analysis_identity"]["phase"] == phase
        assert a["analysis_identity"]["backend"] == "offline"
        assert a["analysis_identity"]["experiment_version"] == "retrieval-diagnostics-v2"
        assert analyze(out / "raw", shared)["analysis_path"] == a["analysis_path"]
    assert outputs[0] != outputs[1] and all(p.exists() for p in outputs)
    oracle_bytes = outputs[0].read_bytes()
    # Another physical run with identical design still gets a distinct source namespace.
    import shutil

    shutil.copytree(tmp_path / "oracle/raw", tmp_path / "copy/raw")
    clone = analyze(tmp_path / "copy/raw", shared)
    assert Path(clone["analysis_path"]) not in outputs
    assert outputs[0].read_bytes() == oracle_bytes
    # Never overwrite an old flat result in the requested parent.
    (shared / "analysis.json").write_text("legacy asset")
    analyze(tmp_path / "rerank/raw", shared)
    assert (shared / "analysis.json").read_text() == "legacy asset"
