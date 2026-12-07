from copy import deepcopy
from typing import Any

from causal_eval.core.exceptions import InterventionError
from causal_eval.core.schemas import AgentSnapshot, InterventionSpec
from causal_eval.intervention.operators import apply_operator
from causal_eval.intervention.validation import InterventionRegistry


class InterventionEngine:
    def __init__(self, registry: InterventionRegistry | None = None):
        self.registry = registry or InterventionRegistry()

    def apply(
        self, snapshot: AgentSnapshot, specs: list[InterventionSpec]
    ) -> tuple[dict, list[dict]]:
        config = deepcopy(snapshot.execution_config)
        provenance = []
        for spec in specs:
            if spec.checkpoint_id != snapshot.checkpoint_id:
                raise InterventionError("Intervention does not match restored boundary")
            # Adapter advertises mechanisms still downstream of the boundary.
            allowed = snapshot.agent_state.get("mutable_targets", [])
            changed_targets = (
                [f"{spec.target}.{key}" for key in spec.value]
                if spec.operator == "parameter_override" and isinstance(spec.value, dict)
                else [spec.target]
            )
            if not changed_targets or not set(changed_targets) <= set(allowed):
                raise InterventionError(
                    f"Target is upstream of boundary or unsupported: {spec.target}"
                )
            node: dict[str, Any] = config
            parts = spec.target.split(".")
            for part in parts[:-1]:
                if part not in node or not isinstance(node[part], dict):
                    raise InterventionError("Target does not resolve")
                node = node[part]
            key = parts[-1]
            if key not in node:
                raise InterventionError("Target does not resolve")
            old = deepcopy(node[key])
            new = apply_operator(old, spec.operator, spec.value)
            if spec.operator == "parameter_override":
                for subkey, subvalue in spec.value.items():
                    self.registry.validate(f"{spec.target}.{subkey}", subvalue)
            else:
                self.registry.validate(spec.target, new)
            node[key] = new
            provenance.append(
                {
                    "spec": spec.model_dump(),
                    "before": old,
                    "after": deepcopy(new),
                    "expression": f"do({spec.target} = {new!r})",
                }
            )
        return config, provenance
