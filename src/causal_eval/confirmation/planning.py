import json
import math
from pathlib import Path

from causal_eval.confirmation.config import ConfirmationConfig


def budget(config: ConfirmationConfig, old_summary: Path) -> dict:
    old = json.loads(old_summary.read_text())
    costs = old["costs"]
    full = costs["full"]
    snap = costs["by_checkpoint"]["after_read"]
    prices = config.prices_per_million
    per_question = (full["usd"] + snap["standalone_measured_component_usd"]) / 50
    normalized = (
        (
            full["input_tokens"] * prices["input"]
            + full["output_tokens"] * prices["output"]
            + snap["standalone_input_tokens"] * prices["input"]
            + snap["standalone_output_tokens"] * prices["output"]
        )
        / 1e6
        / 50
    )
    counts = {"plan": 9, "read": 9, "answer": 12}
    cap = (
        sum(
            v
            * (
                (config.max_input_tokens + 512) * prices["input"]
                + config.output_limits[k] * prices["output"]
            )
            / 1e6
            for k, v in counts.items()
        )
        * config.max_attempts
    )
    cohorts = {"smoke": 2, "cost": 40, "confirmation": 600}
    phases = {
        name: {
            "questions": n,
            "jobs": n * 15,
            "full_runs": n * 6,
            "prefixes": n * 3,
            "suffixes": n * 6,
            "calls_no_retries": n * 30,
            "old_workload_price_projection_usd": n * per_question,
            "no_cache_normalization_projection_usd": n * normalized,
            "max_token_all_attempts_bound_usd": n * cap,
        }
        for name, n in cohorts.items()
    }
    raw_sd = old["effects"]["differences"]["after_read"]["se"] * math.sqrt(50)
    return {
        "model": config.model,
        "prices": prices,
        "phases": phases,
        "total_calls_no_retries": 642 * 30,
        "old_workload_projection_usd": 642 * per_question,
        "no_cache_normalization_projection_usd": 642 * normalized,
        "max_token_all_attempts_bound_usd": 642 * cap,
        "requested_estimated_ledger_cap_usd": config.budget_usd,
        "cap_may_pause_before_completion": 642 * cap > config.budget_usd,
        "runtime_projection_hours": 642
        * 30
        * old["costs"]["all_stages_total"]["model_seconds"]
        / old["costs"]["all_stages_total"]["model_calls"]
        / 3600,
        "precision_planning": {
            "objective": "pointwise 95% interval half-width .02, not equivalence power",
            "old_pilot_sd": raw_sd,
            "old_normal_approximation_n": math.ceil((1.96 * raw_sd / 0.02) ** 2),
            "fixed_confirmation_questions": 600,
            "adaptive_increase_allowed": False,
        },
        "status": "NEW PAID CALLS NOT AUTHORIZED / NOT RUN",
        "limitations": [
            "Larger corpus changes difficulty, variance and token/cache usage; old costs are not a guarantee",
            "Provider cache namespace is not cache disabling; actual billed invoice unavailable",
            "Conservative bound is over every input/output cap and every permitted attempt",
            "A separate approval is required; the completed pilot authorization is not reused",
            "No equivalence alpha/power claim: a half-width target is not containment within the equivalence band",
        ],
    }
