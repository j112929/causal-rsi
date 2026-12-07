from copy import deepcopy
from typing import Any, Protocol

from causal_eval.core.exceptions import ReplayError


class EnvironmentAdapter(Protocol):
    def fork(self) -> "EnvironmentAdapter": ...
    def invoke(self, tool: str, arguments: dict[str, Any]) -> Any: ...


class MockEnvironment:
    """Explicit argument-keyed mock tools; no network or host process access."""

    def __init__(self, responses: dict[str, Any]):
        self.responses = deepcopy(responses)

    def fork(self) -> "MockEnvironment":
        return MockEnvironment(self.responses)

    def invoke(self, tool: str, arguments: dict[str, Any]) -> Any:
        from causal_eval.snapshot.serializer import StateSerializer

        key = tool + ":" + StateSerializer.dumps(arguments).decode()
        if key not in self.responses:
            raise ReplayError("No mock response for changed tool arguments")
        return deepcopy(self.responses[key])
