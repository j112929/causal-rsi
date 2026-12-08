import runpy

import numpy as np

v3 = runpy.run_path("scripts/calibration_v3.py")


def test_studentized_matches_manual_inversion():
    x = np.array([-0.8, -0.3, 0.1, 0.2, 0.5, 0.9])
    draws = np.random.default_rng(9).integers(6, size=(499, 6))
    ci = v3["studentized"](x, draws)
    b = x[draws]
    pivots = (b.mean(1) - x.mean()) / (b.std(1, ddof=1) / np.sqrt(6))
    q = np.quantile(pivots, [0.025, 0.975])
    assert np.allclose(ci, x.mean() - q[::-1] * x.std(ddof=1) / np.sqrt(6))


def test_studentized_degenerate_not_silently_deleted():
    assert v3["studentized"](np.zeros(10), np.zeros((20, 10), dtype=int)) is None


def test_v3_preserves_population_guard_and_sparse_safety():
    x = np.zeros(50)
    cost = np.linspace(1, 2, 50)
    result = v3["analysis"](x, x, cost, 0.7 * cost + np.sin(cost) * 0.03, False)
    assert not result["effect_difference"]["available"]
    assert result["full_ate"]["ci95"][0] < 0 < result["full_ate"]["ci95"][1]
    assert result["cost"]["difference_ci95"][1] < 0


def test_v3_independent_seeds_and_not_production_eligible():
    c = v3["Config"]()
    assert c.calibration_seed not in {c.debug_seed, 8261208, 7261208}
    assert not c.identity()["production_eligible"]


def test_nonconstant_observed_panel_with_one_degenerate_draw_is_unavailable():
    x = np.r_[np.zeros(40), np.ones(10)]
    draws = np.random.default_rng(5).integers(50, size=(499, 50))
    draws[0] = 0
    assert x.std() > 0
    assert v3["studentized"](x, draws) is None
