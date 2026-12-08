import runpy

import numpy as np
import pytest

v4 = runpy.run_path("scripts/calibration_v4.py")


def test_zero_variance_has_nonzero_uncertainty():
    e = v4["interval"](np.zeros(600), (-2, 2))
    assert e["available"] and e["variance"] == 0
    assert e["ci95"][0] < -0.02 < 0.02 < e["ci95"][1]
    assert np.isclose(e["half_width_unclipped"], 28 * np.log(80) / (3 * 599))


def test_empirical_bernstein_matches_formula_and_support():
    x = np.linspace(-1, 1, 200)
    e = v4["interval"](x, (-1, 1))
    half = np.sqrt(2 * x.var(ddof=1) * np.log(80) / 200) + 14 * np.log(80) / (3 * 199)
    assert np.isclose(e["half_width_unclipped"], half)
    assert np.allclose(e["ci95"], [-half, half])
    e = v4["interval"](np.ones(20), (-1, 1))
    assert e["ci95"][1] == 1
    assert e["ci95"][0] < 1


def test_no_silent_missing_or_out_of_support():
    for x in [np.array([0]), np.array([0, np.nan]), np.array([0, 2])]:
        with pytest.raises(ValueError):
            v4["interval"](x, (-1, 1))


def test_affine_equivariance():
    x = np.random.default_rng(11).uniform(-1, 1, 100)
    a = v4["interval"](x, (-1, 1))
    b = v4["interval"](3 * x + 7, (4, 10))
    assert np.allclose(b["ci95"], 3 * np.array(a["ci95"]) + 7)


def test_production_and_cost_not_qualified():
    identity = v4["identity"]()
    assert not identity["production_eligible"]
    assert identity["validation_repetitions"] == 5000
    assert identity["validation_seed"] not in {8261208, 18261208, identity["debug_seed"]}
