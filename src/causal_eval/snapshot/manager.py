from typing import Any

from causal_eval.core.schemas import AgentSnapshot, new_id
from causal_eval.snapshot.store import SnapshotStore


class SnapshotManager:
    def __init__(self, store: SnapshotStore):
        self.store = store

    def capture(self, adapter: Any, task: dict, checkpoint: str) -> AgentSnapshot:
        data = adapter.capture(task, checkpoint)
        return self.store.put(AgentSnapshot(run_id=new_id(), checkpoint_id=checkpoint, **data))

    def restore(self, snapshot: AgentSnapshot) -> AgentSnapshot:
        # Always load from verified bytes, never trust mutable caller state.
        return self.store.get(snapshot.content_hash)
