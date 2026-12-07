from time import time_ns
from typing import Any

from opentelemetry import trace

from causal_eval.core.schemas import TraceEvent
from causal_eval.snapshot.serializer import StateSerializer
from causal_eval.trace.store import TraceStore


class TraceRecorder:
    def __init__(self, store: TraceStore, sensitive_fields: set[str] | None = None):
        self.store = store
        self.sensitive = {
            s.lower()
            for s in (
                sensitive_fields
                or {"password", "secret", "api_key", "authorization", "access_token"}
            )
        }
        self.tracer = trace.get_tracer("causal_eval")

    def redact(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: "[REDACTED]" if k.lower() in self.sensitive else self.redact(v)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [self.redact(v) for v in value]
        return value

    def record(self, run_id: str, event_type: Any, component: str, **kwargs: Any) -> TraceEvent:
        event = TraceEvent(
            run_id=run_id,
            event_type=event_type,
            component=component,
            timestamp_ns=time_ns(),
            **self.redact(kwargs),
        )
        StateSerializer.dumps(event.model_dump())
        known = {e.event_id for e in self.store.events(run_id)}
        dependencies = set(event.depends_on)
        if event.parent_event_id:
            dependencies.add(event.parent_event_id)
        if not dependencies <= known:
            raise ValueError("Dependencies must refer to earlier recorded events in the same run")
        with self.tracer.start_as_current_span(component) as span:
            span.set_attribute("causal.run_id", run_id)
            span.set_attribute("causal.event_id", event.event_id)
            span.set_attribute("causal.event_type", event_type)
            span.set_attribute("causal.depends_on", list(dependencies))
            self.store.append(event)
        return event
