from typing import Any

from causal_eval.core.exceptions import ReplayError
from causal_eval.core.schemas import AgentSnapshot, InterventionSpec, RunOutcome, new_id
from causal_eval.intervention.engine import InterventionEngine
from causal_eval.replay.policy import ReplayPolicy
from causal_eval.snapshot.manager import SnapshotManager
from causal_eval.trace.recorder import TraceRecorder


class ReplayEngine:
    def __init__(self, adapter: Any, snapshots: SnapshotManager, recorder: TraceRecorder):
        self.adapter, self.snapshots, self.recorder = adapter, snapshots, recorder
        self.interventions = InterventionEngine()

    def replay(
        self,
        snapshot: AgentSnapshot,
        policy: ReplayPolicy | None = None,
        specs: list[InterventionSpec] | None = None,
        seed: int = 0,
        recorded_run_id: str | None = None,
        run_id: str | None = None,
    ) -> tuple[RunOutcome, dict]:
        policy = policy or ReplayPolicy()
        restored = self.snapshots.restore(snapshot)
        run_id = run_id or new_id()
        if policy.mode == "recorded":
            if specs:
                raise ReplayError("Recorded replay cannot apply interventions")
            events = self.recorder.store.events(recorded_run_id or snapshot.run_id)
            outcomes = [e for e in events if e.event_type == "outcome"]
            if not outcomes:
                raise ReplayError("No complete historical outcome")
            mapping: dict[str, str] = {}
            for event in events:
                data = event.model_dump(exclude={"event_id", "run_id", "timestamp_ns"})
                data["depends_on"] = [mapping[d] for d in event.depends_on]
                data["parent_event_id"] = (
                    mapping.get(event.parent_event_id) if event.parent_event_id else None
                )
                clone = self.recorder.record(run_id, **data)
                mapping[event.event_id] = clone.event_id
            return RunOutcome(
                run_id=run_id,
                task_id=str(restored.agent_state["task"].get("id", "task")),
                metrics=outcomes[-1].output,
            ), {"mode": "recorded", "recomputed": False}
        if specs and policy.mode != "intervention":
            raise ReplayError("Interventions require intervention replay")
        if (
            not restored.environment_state.get("isolated")
            and not policy.allow_external_side_effects
        ):
            raise ReplayError("External side effects require explicit opt-in")
        config, provenance = self.interventions.apply(restored, specs or [])
        outcome = self.adapter.run(restored, config, seed, self.recorder, run_id)
        return outcome, {
            "mode": policy.mode,
            "provenance": provenance,
            "recomputed": True,
            "cache_policy": "recompute all operations after checkpoint",
        }
