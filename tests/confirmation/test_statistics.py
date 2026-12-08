import numpy as np
import pytest

from causal_eval.confirmation.calibration import generate, legacy_percentile, scenarios, wilson
from causal_eval.confirmation.statistics import interval, joint_analysis


def test_shared_question_draws_keep_reference_covariance():
    x = np.random.default_rng(3).normal(0, 0.1, 100)
    costs = np.arange(100) / 100 + 1
    result = joint_analysis(x, x, costs, 0.8 * costs + np.sin(costs) * 0.01, samples=499)
    assert result["effect_difference"]["estimate"] == 0
    assert result["joint_percentile_comparison"]["effect_difference"]["ci95"] == [0, 0]
    assert result["effect_difference"]["ci95"][0] < 0 < result["effect_difference"]["ci95"][1]
    assert result["effect_difference"]["conservative_fallback"]
    assert result["cost"]["ratio"] < 1


def test_rare_zero_observations_not_zero_population_interval():
    e = interval(np.zeros(200), (-1, 1))
    assert e["conservative_fallback"]
    assert e["ci95"][0] < -0.01 and e["ci95"][1] > 0.01


def test_population_and_sample_conditional_oracles_are_distinct():
    scenario = next(s for s in scenarios() if s.name == "pre_boundary_failure")
    p = generate(scenario, 42)
    assert not p["comparable"]
    assert p["oracle"]["full_ate"] != p["oracle"]["snapshot_ate"]
    assert p["legacy_oracle"]["snapshot_ate"] != p["oracle"]["snapshot_ate"]
    assert p["sample_conditional_oracle"]["full_ate"] != p["oracle"]["full_ate"]
    result = joint_analysis(
        p["full"], p["snapshot"], p["full_cost"], p["snapshot_cost"], False, 199
    )
    assert not result["effect_difference"]["available"]
    assert not legacy_percentile(p, 199, 42)["effect_difference"]["available"]


def test_known_positive_negative_and_method_bias_oracles():
    for name, value in [
        ("positive_n50", 0.15),
        ("negative_n50", -0.15),
        ("known_method_difference", 0.1),
    ]:
        p = generate(next(s for s in scenarios() if s.name == name), 5)
        assert p["oracle"]["full_ate"] == pytest.approx(value)
        if name == "known_method_difference":
            assert p["oracle"]["effect_difference"] == pytest.approx(0.03)


def test_wilson_uncertainty_and_degenerate_cost():
    assert wilson(950, 1000)[0] < 0.95 < wilson(950, 1000)[1]
    assert wilson(0, 1000)[1] > 0
    x = np.arange(20) / 100
    result = joint_analysis(x, x, np.arange(20) + 1, 0.75 * (np.arange(20) + 1), samples=199)
    assert not result["cost"]["available"]


def test_calibration_resume_truncates_only_partial_last_record(tmp_path):
    import json

    from causal_eval.confirmation.calibration import Scenario, simulate_cell
    from causal_eval.confirmation.config import ConfirmationConfig

    cfg = ConfirmationConfig(calibration_bootstrap=199)
    scenario = Scenario("resume_test", n=20)
    first = simulate_cell(scenario, cfg, 5, 773, tmp_path, "debug")
    raw = tmp_path / "resume_test.jsonl"
    lines = raw.read_text().splitlines(keepends=True)
    raw.write_text("".join(lines[:3]) + '{"partial":')
    (tmp_path / "resume_test.json").unlink()
    second = simulate_cell(scenario, cfg, 5, 773, tmp_path, "debug")
    assert first == second
    assert len(raw.read_text().splitlines()) == 5
    assert all(
        json.loads(line)["replicate"] == i for i, line in enumerate(raw.read_text().splitlines())
    )
