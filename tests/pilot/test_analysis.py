from copy import deepcopy

import pytest

from causal_eval.pilot.analysis import joint_bootstrap
from causal_eval.pilot.budget import budget_estimate
from causal_eval.pilot.config import CHECKPOINTS, PilotConfig


def panel():
    rows = []
    ids = [str(i) for i in range(50)]
    for i, qid in enumerate(ids):
        rows.append(
            {
                "method": "prefix",
                "task_id": qid,
                "status": "complete",
                "reached": dict.fromkeys(CHECKPOINTS, True),
            }
        )
        for method in ["full", *CHECKPOINTS]:
            for p in range(3):
                for arm in ["A", "B"]:
                    correct = int(i % 4 == 0) if arm == "A" else int(i % 3 == 0)
                    rows.append(
                        {
                            "method": method,
                            "task_id": qid,
                            "arm": arm,
                            "status": "complete",
                            "correct": correct,
                            "reached": dict.fromkeys(CHECKPOINTS, True),
                        }
                    )
    return rows, ids


def test_joint_resampling_includes_reference_covariance():
    rows, ids = panel()
    result = joint_bootstrap(rows, ids, samples=1000)
    assert result["methods"]["full"]["se"] > 0
    for cp in CHECKPOINTS:
        assert result["differences"][cp]["difference"] == 0
        assert result["differences"][cp]["ci95"] == [0, 0]
        assert result["methods"][cp]["task_clusters"] == 50
    # Repeating branch observations never increases the number of independent tasks.
    duplicate = rows + [deepcopy(r) for r in rows if r["method"] in CHECKPOINTS]
    repeated = joint_bootstrap(duplicate, ids, samples=1000)
    assert repeated["methods"]["after_plan"]["se"] == result["methods"]["after_plan"]["se"]


def test_failures_remain_denominators_and_reach_withholds_difference():
    rows, ids = panel()
    original = joint_bootstrap(rows, ids, samples=300)
    row = next(r for r in rows if r["method"] == "full" and r["arm"] == "B" and r["correct"] == 1)
    row["status"] = "failed"
    row["correct"] = 0
    changed = joint_bootstrap(rows, ids, samples=300)
    assert changed["methods"]["full"]["ate"] == pytest.approx(
        original["methods"]["full"]["ate"] - 1 / 150
    )
    assert changed["methods"]["full"]["runtime_failures"] == 1
    rows[0]["reached"]["after_read"] = False
    result = joint_bootstrap(rows, ids, samples=300)
    assert "unavailable" in result["differences"]["after_read"]
    assert "difference" in result["differences"]["after_plan"]


def test_budget_arithmetic_is_prospective_not_measured():
    b = budget_estimate(PilotConfig())
    assert b["total_calls_without_retries"] == 2856
    assert b["stages"]["main"]["calls_without_retries"] == 2700
    assert b["stages"]["recovery"]["calls_without_retries"] == 120
    assert b["stages"]["smoke"]["calls_without_retries"] == 36
    assert b["conservative_total_usd"] < 20
    assert (
        b["paid_execution_status"]
        == "Estimate only; inspect run ledger for actual execution status"
    )
