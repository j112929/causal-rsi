import json
from copy import deepcopy

import pytest
from retrieval_diagnostics.baseline import grade, rebuild
from retrieval_diagnostics.evidence import (
    LexicalDiversityReranker,
    PublicQuestion,
    answer_messages,
    input_tokens,
    locator,
    oracle_docs,
    pack,
    support_audit,
)
from retrieval_diagnostics.experiment import analyze, cases, identity, run

from causal_eval.pilot.model import ModelFailure


def test_oracle_has_no_gold_channel(archive):
    q = deepcopy(archive.questions[0])
    before = oracle_docs(locator(q), q["context"])
    q["answer"] = "SECRET_EVAL_ONLY_SENTINEL"
    assert oracle_docs(locator(q), q["context"]) == before
    assert "SECRET_EVAL_ONLY_SENTINEL" not in str(before)
    with pytest.raises(TypeError):
        PublicQuestion(q["id"], q["question"], q["answer"])


def test_all_prompt_inputs_invariant_to_gold_and_branch_isolation(archive):
    qid = min(archive.by_question)
    q = archive.by_question[qid]
    old = q["answer"]
    first = list(cases(archive, 1))
    try:
        q["answer"] = "CHANGED_GOLD_DO_NOT_SEND"
        second = list(cases(archive, 1))
    finally:
        q["answer"] = old
    assert len(first) == 21
    assert [r["messages"] for r in first] == [r["messages"] for r in second]
    assert all("CHANGED_GOLD_DO_NOT_SEND" not in str(r["messages"]) for r in second)
    originals = deepcopy(first)
    first[0]["messages"][0]["content"] = "MUTATED"
    assert first[1:] == originals[1:]
    for prefix in range(3):
        group = [r for r in second if r["prefix_id"] == prefix]
        assert (
            len(
                {(r["prefix_hash"], r["snapshot_hash"], r["seed"], r["query_final"]) for r in group}
            )
            == 1
        )
        clean = next(r for r in group if r["condition"] == "oracle_clean")
        assert len(clean["messages"]) == 3


def test_ranker_label_free_deterministic_no_mutation():
    q = PublicQuestion("q", "Which city contains Alpha?")
    docs = [
        {"id": str(i), "title": title, "text": text}
        for i, (title, text) in enumerate(
            [
                ("Alpha", "Alpha is in Beta city."),
                ("Other", "unrelated"),
                ("Beta", "Beta is a city."),
                ("Alpha other", "Alpha Alpha"),
            ]
        )
    ]
    before = deepcopy(docs)
    ranker = LexicalDiversityReranker()
    assert ranker.rank(q, "Alpha Beta city", docs, 3) == ranker.rank(
        q, "Alpha Beta city", list(reversed(docs)), 3
    )
    assert docs == before


def test_same_packer_budget_dedup_and_no_state_mutation():
    history = [{"role": "system", "content": "QA"}, {"role": "user", "content": "Where?"}]
    docs = [
        {"id": str(i), "title": "Title" + str(i), "text": "Sentence one. " * 500} for i in range(8)
    ]
    before = deepcopy(docs)
    a, log = pack(history, docs + [docs[0]], 700, 400, 320)
    b, again = pack(history, docs + [docs[0]], 700, 400, 320)
    assert a == b and log == again and docs == before
    assert input_tokens(answer_messages(history, a)) <= 700 and log["evidence_tokens"] <= 400
    assert len({d["id"] for d in a}) == len(a)
    with pytest.raises(ValueError):
        pack(history, docs, 1, 400)


def test_title_hit_is_not_support_sentence_visibility():
    q = {
        "context": {"title": ["Doc"], "sentences": [["The full support sentence is here."]]},
        "supporting_facts": {"title": ["Doc"], "sent_id": [0]},
    }
    docs = [{"id": "d", "title": "Doc", "text": "Doc\nThe full support"}]
    a = support_audit(q, docs, {"d": {"sentences": q["context"]["sentences"][0]}})
    assert a["all_titles"] and not a["all_sentences"]
    assert a["facts"][0]["loss"] == "truncated_or_packed"


def test_scoring_format_and_unknown():
    assert grade('{"answer":"unknown"}', "x")["unknown"]
    assert not grade('{"answer":"x","reason":"y"}', "x")["strict_format_valid"]
    assert grade('{"answer":"The Ansonia"}', "Ansonia")["correct"]
    assert not grade("not json", "x")["format_valid"]


def test_baseline_matches_saved_report_and_pairs(archive, tmp_path):
    result = rebuild(archive, tmp_path)
    assert result["baseline_numbers_match_archive"] and result["all_rows"] == 1200
    assert result["groups"]["full/A"]["branch_counts"]["correct"] == 55
    assert result["groups"]["full/B"]["branch_counts"]["correct"] == 48
    assert result["after_read_transitions"]["correct_to_wrong"] == 13
    assert result["after_read_transitions"]["wrong_to_correct"] == 8
    assert result["transition_denominator"] == 150


def make_plan(archive, tmp_path):
    plan = tmp_path / "plan"
    plan.mkdir()
    (plan / "manifest.json").write_text(json.dumps(identity(archive)))
    (plan / "cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in cases(archive, 1)))
    return plan


def test_offline_run_dedup_and_saved_analysis(archive, tmp_path):
    plan = make_plan(archive, tmp_path)
    out = tmp_path / "run"
    a = run(archive, plan, out, limit_questions=1)
    b = run(archive, plan, out, limit_questions=1)
    assert a == b and a["jobs"] == 21 and a["calls"] == 0
    result = analyze(out / "raw", tmp_path / "analysis")
    assert result["complete_panel"] and result["backend"] == "offline"
    assert all(g["independent_questions"] == 1 for g in result["groups"].values())
    assert "OFFLINE FIXTURE" in result["status"]


def test_failures_retained_and_not_rerun(archive, tmp_path, monkeypatch):
    plan = make_plan(archive, tmp_path)

    def fail(*args, **kwargs):
        raise ModelFailure("fixture_failure")

    monkeypatch.setattr("retrieval_diagnostics.experiment.OfflineModel.complete", fail)
    out = tmp_path / "failed"
    run(archive, plan, out, limit_questions=1)
    result = analyze(out / "raw", tmp_path / "analysis")
    assert sum(g["failures"] for g in result["groups"].values()) == 21
    assert run(archive, plan, out, limit_questions=1)["jobs"] == 21


def test_new_paid_gate_and_stale_plan(archive, tmp_path):
    plan = make_plan(archive, tmp_path)
    with pytest.raises(PermissionError):
        run(archive, plan, tmp_path / "real", backend="real", approve=False, budget=5)
    with pytest.raises(PermissionError):
        run(archive, plan, tmp_path / "real", backend="real", approve=True, budget=5)
    m = json.loads((plan / "manifest.json").read_text())
    m["schema"] = "stale"
    (plan / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError):
        run(archive, plan, tmp_path / "offline")
