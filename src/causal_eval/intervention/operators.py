from copy import deepcopy
from typing import Any

from causal_eval.core.exceptions import InterventionError


def apply_operator(old: Any, operator: str, value: Any) -> Any:
    if operator in {"replace", "component_substitution"}:
        if operator == "component_substitution" and not isinstance(old, str):
            raise InterventionError("Component substitution requires a named component")
        return deepcopy(value)
    if operator in {"enable", "disable"}:
        if type(old) is not bool:
            raise InterventionError("Enable/disable requires a boolean mechanism")
        return operator == "enable"
    if operator == "parameter_override" and isinstance(old, dict) and isinstance(value, dict):
        return {**deepcopy(old), **deepcopy(value)}
    raise InterventionError("Unsupported operator for target")
