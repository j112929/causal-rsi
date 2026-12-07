import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from causal_eval.core.exceptions import SnapshotError
from causal_eval.core.schemas import TraceEvent
from causal_eval.snapshot.serializer import StateSerializer
from causal_eval.trace.recorder import TraceRecorder


def test_trace_roundtrip_redaction_dependencies(runtime, tmp_path):
    recorder = runtime.recorder
    a = recorder.record(
        "r", "llm", "model", input={"api_key": "sensitive", "nested": [1, None, True, 2.5]}
    )
    b = recorder.record("r", "tool", "tool", parent_event_id=a.event_id, depends_on=[a.event_id])
    assert runtime.trace_store.events("r")[1] == b
    assert a.input["api_key"] == "[REDACTED]"
    path = tmp_path / "trace.jsonl"
    runtime.trace_store.export_jsonl("r", path)
    assert [TraceEvent.model_validate_json(s) for s in path.read_text().splitlines()] == [a, b]
    with pytest.raises(ValueError):
        recorder.record("r", "tool", "bad", depends_on=["missing"])


def test_concurrent_events_have_no_invented_edges(runtime):
    with ThreadPoolExecutor(4) as pool:
        events = list(pool.map(lambda i: runtime.recorder.record("r", "tool", str(i)), range(8)))
    assert len(runtime.trace_store.events("r")) == 8
    assert all(not e.depends_on and e.parent_event_id is None for e in events)


def test_otel_export(runtime):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    recorder = TraceRecorder(runtime.trace_store)
    recorder.tracer = provider.get_tracer("test")
    recorder.record("run", "llm", "model")
    assert exporter.get_finished_spans()[0].attributes["causal.run_id"] == "run"
    provider.shutdown()


def test_snapshot_immutable_integrity(runtime):
    snap = runtime.capture({"id": "a"})
    fork = runtime.snapshots.restore(snap)
    fork.execution_config["retrieval"]["top_k"] = 100
    assert runtime.snapshots.restore(snap).execution_config["retrieval"]["top_k"] == 3
    path = runtime.snapshots.store.path / f"{snap.content_hash}.json"
    data = json.loads(path.read_bytes())
    data["checkpoint_id"] = "tampered"
    path.write_text(json.dumps(data))
    with pytest.raises(SnapshotError):
        runtime.snapshots.restore(snap)


@pytest.mark.parametrize("value", [object(), float("nan"), {1: "bad"}, (1, 2), b"bytes"])
def test_unsupported_state(value):
    with pytest.raises(SnapshotError):
        StateSerializer.dumps(value)


def test_json_supported_roundtrip():
    value = {"text": "α", "list": [1, 1.5, None, False, {"nested": []}]}
    assert StateSerializer.loads(StateSerializer.dumps(value)) == value


def test_metadata_kinds_do_not_overwrite_each_other(runtime):
    runtime.trace_store.save("run", "run_snapshot", "hash")
    runtime.trace_store.save("run", "run_adapter", "mock")
    assert runtime.trace_store.load("run", "run_snapshot") == "hash"
    assert runtime.trace_store.load("run", "run_adapter") == "mock"
