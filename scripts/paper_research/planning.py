import json
import zipfile
from collections import defaultdict

from causal_eval.pilot.config import PilotConfig
from paper_research.runner import cells, identity


def budget(workflow="all"):
    archive = zipfile.ZipFile("experiments/pilot-v1/real-evidence.zip")
    calls = [json.loads(x) for x in archive.read("pilot-real/raw/calls.jsonl").splitlines()]
    cfg = PilotConfig()
    means = {}
    for stage in ["plan", "read", "answer"]:
        group = [c for c in calls if c["stage"] == stage and c["status"] == "complete"]
        means[stage] = sum(c["charged_estimate_usd"] for c in group) / len(group)
    result = {
        "status": "PROPOSAL ONLY; no new paid authorization",
        "identity_rule": "workflow-scoped-v2",
        "identities": {
            w: identity(w) for w in (["qa", "numeric"] if workflow == "all" else [workflow])
        },
        "projection_basis": "Old pilot per-stage usage price means, NOT guarantees for new corpus/workflow. Full ceiling includes every attempt. No precision claim.",
        "historical_sunk_total_usd": 1.1898816,
        "scenarios": {},
    }
    for name, n in [("qa", 40), ("numeric", 20)]:
        if workflow != "all" and name != workflow:
            continue
        for phase, count in [("smoke", 2), ("design", n)]:
            counts = defaultdict(int)
            for cell in cells(name, phase):
                p = 1 if cell["checkpoint"] == "after_plan" else 2
                arms = len(cell["candidates"])
                r = cell["repetitions"]
                for i, stage in enumerate(["plan", "read", "answer"]):
                    counts[stage] += count * (arms * r + 2 * (r if i < p else arms * r))
                    if phase == "design" and arms == 2:
                        counts[stage] += count * (2 * r + 2 * (0 if i < p else 2 * r))
            projection = sum(counts[s] * means[s] for s in counts)
            ceiling = sum(
                counts[s] * ((cfg.max_input_tokens + 512) * 0.4 + cfg.output_limits[s] * 1.6) / 1e6
                for s in counts
            )
            result["scenarios"][name + "_" + phase] = {
                "questions": count,
                "model_calls_without_retries": sum(counts.values()),
                "stage_calls": dict(counts),
                "prior_usage_price_projection_usd": projection,
                "two_times_total_usage_price_sensitivity_usd": 2 * projection,
                "one_attempt_reservation_ceiling_usd": ceiling,
                "additional_retry_reservation_usd": ceiling * (cfg.max_attempts - 1),
                "all_attempt_ceiling_usd": ceiling * cfg.max_attempts,
                "grid": "8 independent cold cells (2 boundaries x2 candidate counts x2 repetition allocations); C2 cells also directly measure adding two new interventions to existing prefixes"
                if phase == "design"
                else "one late-boundary, 2-candidate, 1-prefix reliability cell; no accuracy-based continuation",
            }
    result["confirmation"] = {
        "status": "BLOCKED_PENDING_EXPLORATION_AND_STATISTICAL_QUALIFICATION",
        "N": None,
        "precision_or_equivalence_power_guarantee": False,
        "budget": None,
    }
    return result
