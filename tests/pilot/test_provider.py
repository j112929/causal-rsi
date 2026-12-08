import json

import httpx
import pytest

from causal_eval.pilot.config import PilotConfig
from causal_eval.pilot.ledger import BudgetStop, Ledger
from causal_eval.pilot.model import ModelFailure, OpenAIModel


def response(cfg):
    return {
        "model": cfg.model,
        "choices": [{"message": {"content": '{"plan":"p","query":"q"}'}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 10,
            "prompt_tokens_details": {"cached_tokens": 20},
        },
    }


def ledger(tmp_path, cap=20):
    return Ledger(tmp_path / "calls.sqlite", {"backend": "test"}, cap)


def test_paid_permission_gate():
    with pytest.raises(PermissionError):
        OpenAIModel(PilotConfig(), approved=False)


def test_cached_usage_price_dedup_and_secret_not_logged(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-secret")
    cfg = PilotConfig()
    count = []

    def handler(request):
        count.append(request)
        return httpx.Response(200, json=response(cfg))

    model = OpenAIModel(cfg, True, httpx.MockTransport(handler))
    store = ledger(tmp_path)
    messages = [{"role": "user", "content": "question"}]
    first = model.complete(messages, "plan", 1, "job1", store)
    assert model.complete(messages, "plan", 1, "job1", store) == first
    assert len(count) == 1
    model.complete(messages, "plan", 1, "job2", store)
    assert len(count) == 2  # No cross-branch response reuse.
    calls = store.calls()
    assert calls[0]["usage"]["cached_tokens"] == 20
    assert calls[0]["charged_estimate_usd"] == pytest.approx(0.00005)
    assert "unit-secret" not in json.dumps(calls + store.events())
    model.client.close()


def test_retry_accounts_every_attempt(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-secret")
    cfg = PilotConfig(retry_delay_seconds=0)
    count = []

    def handler(request):
        count.append(1)
        return httpx.Response(429) if len(count) == 1 else httpx.Response(200, json=response(cfg))

    model = OpenAIModel(cfg, True, httpx.MockTransport(handler))
    store = ledger(tmp_path)
    model.complete([{"role": "user", "content": "q"}], "plan", 1, "job", store)
    calls = store.calls()
    assert len(calls) == 2 and calls[0]["status"] == "http_error"
    assert calls[0]["charged_estimate_usd"] == calls[0]["reservation_usd"] > 0
    assert calls[1]["attempt"] == 2
    model.client.close()


def test_budget_stops_before_request_and_timeout_not_duplicated(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-secret")
    count = []

    def handler(request):
        count.append(1)
        raise httpx.ReadTimeout("no response", request=request)

    model = OpenAIModel(PilotConfig(), True, httpx.MockTransport(handler))
    small = Ledger(tmp_path / "small.sqlite", {}, 0.000001)
    with pytest.raises(BudgetStop):
        model.complete([{"role": "user", "content": "q"}], "plan", 1, "job", small)
    assert count == [] and small.calls() == []
    store = ledger(tmp_path)
    with pytest.raises(ModelFailure, match="Transport failure"):
        model.complete([{"role": "user", "content": "q"}], "plan", 1, "job", store)
    assert count == [1]
    assert store.calls()[0]["status"] == "unknown"
    assert store.calls()[0]["charged_estimate_usd"] > 0
    model.client.close()


def test_cost_conservation_for_real_usage_transport_fixture(tmp_path, monkeypatch):
    from causal_eval.pilot.analysis import cost_report
    from causal_eval.pilot.config import CHECKPOINTS

    monkeypatch.setenv("OPENAI_API_KEY", "unit-secret")
    cfg = PilotConfig()
    model = OpenAIModel(
        cfg, True, httpx.MockTransport(lambda request: httpx.Response(200, json=response(cfg)))
    )
    store = ledger(tmp_path)
    identities = (
        [("p", "prefix", "")]
        + [(cp + a, cp, a) for cp in CHECKPOINTS for a in ["A", "B"]]
        + [("f", "full", "A")]
    )
    for key, method, arm in identities:
        store.save_job(
            {"run_id": key, "stage": "main", "method": method, "arm": arm, "status": "complete"}
        )
        model.complete(
            [{"role": "user", "content": "q"}],
            "plan" if method == "prefix" else "answer",
            1,
            key,
            store,
        )
        if method == "prefix":
            model.complete([{"role": "user", "content": "read"}], "read", 1, key, store)
            for cp in CHECKPOINTS:
                store.event(key, "snapshot_save", checkpoint=cp, bytes=100, duration_seconds=0.001)
    report = cost_report(store)
    assert report["snapshot_first_campaign"]["usd"] == pytest.approx(0.0004)
    assert sum(
        v["first_campaign_allocated_usd"] for v in report["by_checkpoint"].values()
    ) == pytest.approx(0.0004)
    assert report["snapshot_first_campaign"]["input_tokens"] == 800
    assert report["snapshot_first_campaign"]["cached_tokens"] == 160
    assert report["snapshot_first_campaign"]["output_tokens"] == 80
    assert report["by_checkpoint"]["after_plan"][
        "standalone_measured_component_usd"
    ] == pytest.approx(0.00015)
    assert report["by_checkpoint"]["after_read"][
        "standalone_measured_component_usd"
    ] == pytest.approx(0.0002)
    assert report["by_checkpoint"]["after_read"][
        "additional_candidate_projection_usd"
    ] == pytest.approx(0.00005)
    model.client.close()
