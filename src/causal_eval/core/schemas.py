from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def new_id() -> str:
    return uuid4().hex


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TraceEvent(Schema):
    run_id: str
    event_id: str = Field(default_factory=new_id)
    parent_event_id: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    event_type: Literal[
        "llm",
        "tool",
        "retrieval",
        "memory_read",
        "memory_write",
        "planning",
        "state_transition",
        "retry",
        "error",
        "outcome",
    ]
    component: str
    timestamp_ns: int
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    state_before_ref: str | None = None
    state_after_ref: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentSnapshot(Schema):
    snapshot_id: str = Field(default_factory=new_id)
    run_id: str
    checkpoint_id: str
    agent_state: dict[str, Any]
    memory_state: dict[str, Any] = Field(default_factory=dict)
    environment_state: dict[str, Any] = Field(default_factory=dict)
    execution_config: dict[str, Any]
    model_config_data: dict[str, Any] = Field(default_factory=dict, alias="model_config")
    rng_state: dict[str, Any] = Field(default_factory=dict)
    schema_version: str = "1"
    content_hash: str = ""
    limitations: list[str] = Field(default_factory=list)


class InterventionSpec(Schema):
    intervention_id: str = Field(default_factory=new_id)
    target: str
    operator: Literal[
        "replace", "disable", "enable", "parameter_override", "component_substitution"
    ] = "replace"
    value: Any = None
    checkpoint_id: str
    scope: Literal["run"] = "run"


class RunOutcome(Schema):
    run_id: str
    task_id: str
    metrics: dict[str, float]
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class EffectEstimate(Schema):
    metric: str
    estimand: str = "ATE"
    estimator: str
    control_mean: float
    treatment_mean: float
    effect: float
    standard_error: float
    ci_lower: float
    ci_upper: float
    sample_size: int
    assumptions: list[str]
    diagnostics: dict[str, Any]


class ExperimentResult(Schema):
    experiment_id: str = Field(default_factory=new_id)
    design: Literal["paired", "independent"]
    manifest: dict[str, Any]
    records: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
