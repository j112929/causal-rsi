from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from causal_eval.pilot.config import PilotConfig, digest


class ConfirmationConfig(PilotConfig):
    version: Literal["confirmation-v2"] = "confirmation-v2"
    seed: int = 20261208
    questions: int = Field(default=642, ge=642, le=642)
    smoke_questions: int = Field(default=2, ge=2, le=2)
    cost_questions: int = Field(default=40, ge=40, le=40)
    confirmation_questions: int = Field(default=600, ge=600, le=600)
    checkpoint: Literal["after_read"] = "after_read"
    objective: Literal["precision_not_equivalence"] = "precision_not_equivalence"
    interval_method: Literal["hybrid_cluster_t"] = "hybrid_cluster_t"
    prompt_cache_key: str | None = None
    cache_policy: str = (
        "namespace by study, phase and method; routing hint does not disable provider cache"
    )
    calibration_seed: int = 8261208
    debug_seed: int = 7261208
    calibration_repetitions: int = Field(default=2000, ge=1000)
    calibration_bootstrap: int = Field(default=499, ge=199)
    coverage_lower_bound_min: float = 0.93
    false_positive_upper_bound_max: float = 0.07
    confidence_level: float = 0.95

    def identity(self) -> dict:
        return {
            **super().identity(),
            "estimand": "equal-question mean treatment contrast",
            "failure_rule": "runtime failures count incorrect; pre-boundary loss withholds method delta",
            "selection": "exclude old pilot IDs; SHA256 seed:id; disjoint 2/40/600 slices",
            "precision_rule": "pointwise interval half-width target .02; no equivalence conclusion",
            "cache_namespace_rule": "SHA256(protocol_hash:phase:method)",
            "interval_fallback": "Hoeffding bound for bounded task contrasts if fewer than 10 nonzero clusters, fewer than 10 non-boundary clusters, or zero variance",
            "statistical_gate": "independent validation suite; no threshold/seed adaptation to pass",
        }


def load_config(path: str | Path) -> ConfirmationConfig:
    c = ConfirmationConfig.model_validate(yaml.safe_load(Path(path).read_text()))
    if c.model != "gpt-4.1-mini-2025-04-14" or c.arms != {"A": 3, "B": 8}:
        raise ValueError("The selected model and intervention are frozen")
    if c.calibration_seed == c.debug_seed:
        raise ValueError("Debug and validation seeds must differ")
    return c


def cache_namespace(config: ConfirmationConfig, phase: str, method: str) -> str:
    return digest([config.identity(), phase, method])
