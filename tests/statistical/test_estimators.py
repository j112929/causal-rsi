import numpy as np
import pytest

from causal_eval.benchmarks import synthetic_benchmark
from causal_eval.estimation.ate import estimate_ate
from causal_eval.estimation.cate import estimate_cate
from causal_eval.estimation.diagnostics import holm_adjust


@pytest.mark.parametrize("effect", [-0.4, 0, 0.4])
def test_known_effect(effect):
    c = np.random.default_rng(42).normal(size=200)
    estimate = estimate_ate(c, c + effect, bootstrap_samples=500)
    assert estimate.effect == pytest.approx(effect)
    assert estimate.ci_lower == pytest.approx(effect)
    assert estimate.ci_upper == pytest.approx(effect)


def test_independent_and_cluster_uncertainty():
    rng = np.random.default_rng(4)
    c = rng.normal(size=500)
    t = rng.normal(0.5, 1, 500)
    independent = estimate_ate(c, t, design="independent", bootstrap_samples=500)
    assert independent.ci_lower < 0.5 < independent.ci_upper
    task_effect = np.repeat(rng.normal(size=50), 10)
    naive = estimate_ate(c, c + task_effect, bootstrap_samples=500)
    clustered = estimate_ate(
        c, c + task_effect, clusters=np.repeat(np.arange(50), 10).tolist(), bootstrap_samples=500
    )
    assert clustered.standard_error > naive.standard_error * 2


def test_heterogeneity():
    c = np.zeros(80)
    treatment = np.array([0.2] * 40 + [-0.3] * 40)
    result = estimate_cate(c, treatment, ["easy"] * 40 + ["hard"] * 40, bootstrap_samples=300)
    assert result["easy"].effect == pytest.approx(0.2)
    assert result["hard"].effect == pytest.approx(-0.3)


def test_monte_carlo_coverage_false_positives_and_bias():
    report = synthetic_benchmark(simulations=60, tasks=60, bootstrap_samples=300)
    for result in report["scenarios"].values():
        assert abs(result["bias"]) < 0.025
        assert result["rmse"] < 0.04
        assert result["coverage"] >= 0.83
    assert report["scenarios"]["zero"]["false_positive_rate"] <= 0.17
    assert abs(report["scenarios"]["zero"]["confounded_observational_contrast"]) > 0.03


def test_invalid_designs_and_correction():
    with pytest.raises(ValueError):
        estimate_ate([1, 2], [1])
    with pytest.raises(ValueError):
        estimate_ate([1, 2], [1, 2], clusters=["a", "a"])
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
