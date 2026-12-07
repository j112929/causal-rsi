from typing import Any

from causal_eval.core.exceptions import InterventionError

TARGETS: dict[str, tuple[type, ...]] = {
    "prompt.template": (str,),
    "retrieval.top_k": (int,),
    "retrieval.strategy": (str,),
    "retrieval.reranking": (bool,),
    "retrieval.context_limit": (int,),
    "tool.selection": (str,),
    "planning.strategy": (str,),
    "memory.policy": (str,),
    "memory.enabled": (bool,),
    "memory.limit": (int,),
    "retry.max_attempts": (int,),
    "model.name": (str,),
    "model.temperature": (float, int),
}
CHOICES = {
    "retrieval.strategy": {"ranked", "reverse", "random"},
    "tool.selection": {"reliable", "flaky", "wrong"},
    "planning.strategy": {"direct", "verify"},
    "memory.policy": {"relevant", "irrelevant", "recent"},
}


class InterventionRegistry:
    def __init__(self) -> None:
        self.targets = TARGETS.copy()

    def register(self, target: str, types: tuple[type, ...]) -> None:
        if target in self.targets:
            raise InterventionError("Target already registered")
        self.targets[target] = types

    def validate(self, target: str, value: Any) -> None:
        if target not in self.targets or type(value) not in self.targets[target]:
            raise InterventionError(f"Invalid target or type: {target}")
        if target in CHOICES and value not in CHOICES[target]:
            raise InterventionError(f"Unknown component: {value}")
        if (
            target
            in {"retrieval.top_k", "retrieval.context_limit", "memory.limit", "retry.max_attempts"}
            and value < 1
        ):
            raise InterventionError("Count parameters must be positive")
        if target == "model.temperature" and not 0 <= value <= 2:
            raise InterventionError("Temperature must be between 0 and 2")
