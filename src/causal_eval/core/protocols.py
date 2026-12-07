from typing import Any, Protocol

from causal_eval.core.schemas import AgentSnapshot, RunOutcome
from causal_eval.trace.recorder import TraceRecorder


class AgentRuntimeAdapter(Protocol):
    name: str

    def capture(self, task: dict[str, Any], checkpoint: str) -> dict[str, Any]: ...
    def run(
        self,
        snapshot: AgentSnapshot,
        config: dict[str, Any],
        seed: int,
        recorder: TraceRecorder,
        run_id: str,
    ) -> RunOutcome: ...
