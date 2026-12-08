import json
from collections import Counter
from pathlib import Path

import httpx
import pytest

from causal_eval.confirmation.analysis import analyze
from causal_eval.confirmation.cli import main
from causal_eval.confirmation.config import ConfirmationConfig, cache_namespace
from causal_eval.confirmation.planning import budget
from causal_eval.pilot.ledger import Ledger
from causal_eval.pilot.model import OpenAIModel


def test_actual_independent_schedule_late_only_and_resume(study):
    result = study.run_phase("smoke")
    assert result["gate_passed"] and result["jobs"] == 30
    rows = study.ledger.jobs("smoke")
    events = study.ledger.events()
    assert sum(r["method"] == "full" for r in rows) == 12
    assert sum(r["method"] == "prefix" for r in rows) == 6
    saves = [e for e in events if e["kind"] == "snapshot_save"]
    assert len(saves) == 6 and all(e["checkpoint"] == "after_read" for e in saves)
    assert sum(e["kind"] == "model" for e in events) == 60
    orders = study.ledger.meta("smoke_method_order")
    assert Counter(v[0] for v in orders.values()) == {"full": 1, "snapshot": 1}
    study.run_phase("smoke")
    assert len(study.ledger.jobs("smoke")) == 30
    assert sum(e["kind"] == "model" for e in study.ledger.events()) == 60
    study.ledger.export(study.output / "raw")
    report = analyze(study.output / "raw", study.output / "analysis")
    assert report["backend"] == "offline-fixture"
    assert report["phases"]["smoke"]["complete_panel"]
    assert not report["phases"]["smoke"]["primary_qualified"]
    assert report["phases"]["confirmation"]["statistical_findings"].startswith("UNAVAILABLE")


def test_old_fifty_excluded_and_three_cohorts_disjoint(study):
    d = study.ledger.manifest["dataset"]
    groups = [set(v) for v in d["cohorts"].values()]
    assert len(set.union(*groups)) == 642
    assert not set.union(*groups) & set(d["excluded_pilot_ids"])
    assert not groups[0] & groups[1] and not groups[1] & groups[2]
    assert len(study.schedule_phase("confirmation")) == 9000


def test_new_paid_authorization_required_before_any_request(tmp_path):
    with pytest.raises(PermissionError, match="New study-specific"):
        main(["--output", str(tmp_path / "real"), "run", "--phase", "smoke", "--backend", "real"])
    with pytest.raises(ValueError, match="evidence required"):
        main(
            [
                "--output",
                str(tmp_path / "real"),
                "run",
                "--phase",
                "smoke",
                "--backend",
                "real",
                "--approve-new-paid",
            ]
        )


def test_cache_namespace_recorded_in_actual_request_hash(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-secret")
    cfg = ConfirmationConfig(prompt_cache_key="isolated-method-fixture")
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": cfg.model,
                "choices": [{"message": {"content": '{"answer":"x"}'}}],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 10,
                    "prompt_tokens_details": {"cached_tokens": 0},
                },
            },
        )

    model = OpenAIModel(cfg, True, httpx.MockTransport(handler))
    ledger = Ledger(tmp_path / "calls.sqlite", {}, 1)
    model.complete([{"role": "user", "content": "q"}], "answer", 1, "job", ledger)
    assert bodies[0]["prompt_cache_key"] == "isolated-method-fixture"
    assert ledger.calls()[0]["prompt_cache_key"] == "isolated-method-fixture"
    assert cache_namespace(cfg, "cost", "full") != cache_namespace(cfg, "cost", "snapshot")
    assert cache_namespace(cfg, "cost", "full") != cache_namespace(cfg, "confirmation", "full")
    model.client.close()


def test_budget_matches_fixed_design_without_reusing_old_approval():
    cfg = ConfirmationConfig()
    root = Path(__file__).resolve().parents[2]
    b = budget(cfg, root / "docs/pilot/real-summary.json")
    assert b["total_calls_no_retries"] == 19260
    assert b["phases"]["smoke"]["calls_no_retries"] == 60
    assert b["phases"]["cost"]["calls_no_retries"] == 1200
    assert b["phases"]["confirmation"]["calls_no_retries"] == 18000
    assert "NOT AUTHORIZED" in b["status"]
    assert b["cap_may_pause_before_completion"]


def test_debug_calibration_cannot_unlock_paid_confirmation(tmp_path):
    from causal_eval.confirmation.config import load_config
    from causal_eval.pilot.config import digest
    from causal_eval.pilot.runner import source_identity

    cfg = load_config("configs/confirmation-v2/study.yaml")
    identity = source_identity()
    v = {
        "passed": True,
        "protocol_hash": digest(cfg.identity()),
        "source_hash": identity["source_hash"],
        "dependency_hash": digest(identity["dependencies"]),
    }
    validation = tmp_path / "v.json"
    validation.write_text(json.dumps(v))
    c = {**v, "tier": "debug"}
    calibration = tmp_path / "c.json"
    calibration.write_text(json.dumps(c))
    with pytest.raises(ValueError, match="Debug calibration"):
        main(
            [
                "--output",
                str(tmp_path / "real"),
                "run",
                "--phase",
                "confirmation",
                "--backend",
                "real",
                "--approve-new-paid",
                "--validation",
                str(validation),
                "--calibration",
                str(calibration),
            ]
        )


def test_failed_statistical_cells_block_cost_and_confirmation(tmp_path):
    from causal_eval.confirmation.config import load_config
    from causal_eval.pilot.config import digest
    from causal_eval.pilot.runner import source_identity

    cfg = load_config("configs/confirmation-v2/study.yaml")
    identity = source_identity()
    v = {
        "passed": True,
        "protocol_hash": digest(cfg.identity()),
        "source_hash": identity["source_hash"],
        "dependency_hash": digest(identity["dependencies"]),
    }
    c = {
        **v,
        "passed": False,
        "tier": "validation",
        "results": [
            {
                "results": {
                    "primary": {
                        "cost_difference": {"gate_passed": False},
                        "effect_difference": {"gate_passed": False},
                    }
                }
            }
        ],
    }
    vf = tmp_path / "v.json"
    vf.write_text(json.dumps(v))
    cf = tmp_path / "c.json"
    cf.write_text(json.dumps(c))
    for phase, message in [
        ("cost", "Cost interval calibration"),
        ("confirmation", "Confirmatory inference blocked"),
    ]:
        with pytest.raises(ValueError, match=message):
            main(
                [
                    "--output",
                    str(tmp_path / "real"),
                    "run",
                    "--phase",
                    phase,
                    "--backend",
                    "real",
                    "--approve-new-paid",
                    "--validation",
                    str(vf),
                    "--calibration",
                    str(cf),
                ]
            )
