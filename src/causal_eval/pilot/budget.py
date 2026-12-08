from causal_eval.pilot.config import CHECKPOINTS, PilotConfig


def budget_estimate(config: PilotConfig) -> dict:
    # plan/read/answer calls: normal data-flow counts, no failures/retries.
    stages = {
        "smoke": {"plan": 6, "read": 14, "answer": 16},
        "recovery": {"plan": 10, "read": 50, "answer": 60},
        "main": {"plan": 450, "read": 1050, "answer": 1200},
    }
    prices = config.prices_per_million

    def price(counts: dict, input_tokens: dict, output_tokens: dict) -> float:
        return sum(
            n * (input_tokens[s] * prices["input"] + output_tokens[s] * prices["output"]) / 1e6
            for s, n in counts.items()
        )

    result: dict[str, dict] = {}
    for stage, counts in stages.items():
        result[stage] = {
            "calls_without_retries": sum(counts.values()),
            "calls_by_step": counts,
            "planning_estimate_usd": price(
                counts,
                {"plan": 300, "read": 1800, "answer": 4300},
                {"plan": 160, "read": 240, "answer": 48},
            ),
            "configured_token_cap_usd_no_retries": price(
                counts, {s: config.max_input_tokens + 512 for s in counts}, config.output_limits
            ),
        }
        result[stage]["conservative_with_attempts_usd"] = (
            result[stage]["configured_token_cap_usd_no_retries"] * config.max_attempts
        )
    return {
        "model": config.model,
        "prices_per_million": prices,
        "price_source": config.price_source,
        "price_status": config.price_status,
        "stages": result,
        "total_calls_without_retries": sum(r["calls_without_retries"] for r in result.values()),
        "planning_total_usd": sum(r["planning_estimate_usd"] for r in result.values()),
        "conservative_total_usd": sum(r["conservative_with_attempts_usd"] for r in result.values()),
        "budget_cap_usd": config.budget_usd,
        "assumptions": [
            "Estimates, not invoices; zero guaranteed cache discount",
            "Planning token averages are unmeasured assumptions, not mock usage",
            "Conservative bound uses max input plus 512 framing tokens and all output caps on every attempt",
            "Unknown HTTP/transport billing retains full reservation; budget stops before another call",
            "Actual provider billing/rate changes can differ; cap is on recorded estimated/reserved spend",
        ],
        "standalone_main_calls": dict(
            zip(CHECKPOINTS, [150 + 600, 150 + 600, 300 + 300], strict=True)
        ),
        "paid_execution_status": "Estimate only; inspect run ledger for actual execution status",
    }
