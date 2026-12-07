from typing import Any

import numpy as np

from causal_eval.estimation.ate import estimate_ate


def estimate_cate(control: Any, treatment: Any, groups: list[str], **kwargs: Any) -> dict:
    """Pre-specified subgroup estimates for aligned paired observations."""
    if len(control) != len(groups) or len(treatment) != len(groups):
        raise ValueError("CATE groups must align with paired observations")
    if kwargs.get("design", "paired") != "paired":
        raise ValueError("CATE currently supports paired subgroup designs")
    result = {}
    clusters = kwargs.pop("clusters", None)
    for group in sorted(set(groups)):
        indices = np.flatnonzero(np.asarray(groups) == group)
        group_clusters = [clusters[i] for i in indices] if clusters is not None else None
        estimate = estimate_ate(
            np.asarray(control)[indices],
            np.asarray(treatment)[indices],
            clusters=group_clusters,
            **kwargs,
        )
        estimate.estimand = f"CATE[{group}]"
        result[group] = estimate
    return result
