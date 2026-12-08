"""Offline candidate only. Never unlocks confirmation-v2 production gates."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Literal

import numpy as np

from causal_eval.confirmation import calibration
from causal_eval.confirmation.config import ConfirmationConfig
from causal_eval.confirmation.statistics import joint_analysis as v2_analysis


class Config(ConfirmationConfig):
    version: Literal["calibration-v3"] = "calibration-v3"
    interval_method: Literal["question_bootstrap_t"] = "question_bootstrap_t"
    debug_seed: int = 17261208
    calibration_seed: int = 18261208

    def identity(self):
        return {
            **super().identity(),
            "candidate_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "production_eligible": False,
        }


def studentized(values, draws, bounds=None):
    """Invert equal-tail bootstrap t pivots, resampling independent questions."""
    values = np.asarray(values, float)
    values = values[np.isfinite(values)]
    n = len(values)
    mean = float(values.mean())
    se = float(values.std(ddof=1) / np.sqrt(n))
    if n < 2 or se < 1e-14:
        return None
    boot = values[draws]
    boot_se = boot.std(axis=1, ddof=1) / np.sqrt(n)
    # No silent deletion of zero-variance bootstrap samples.
    if np.any(boot_se < 1e-14):
        return None
    pivot = (boot.mean(axis=1) - mean) / boot_se
    low, high = np.quantile(pivot, [0.025, 0.975])
    ci = [mean - float(high) * se, mean - float(low) * se]
    if bounds:
        ci = [max(bounds[0], ci[0]), min(bounds[1], ci[1])]
    return ci


def analysis(full, snapshot, full_cost, snapshot_cost, comparable=True, samples=499, seed=20261208):
    result = v2_analysis(full, snapshot, full_cost, snapshot_cost, comparable, samples, seed)
    n = len(full)
    draws = np.random.default_rng(seed).integers(n, size=(samples, n))
    for name, values, bounds in [
        ("full_ate", full, (-1, 1)),
        ("snapshot_ate", snapshot, (-1, 1)),
        ("effect_difference", snapshot - full, (-2, 2)),
    ]:
        e = result[name]
        if not e["available"] or e.get("conservative_fallback"):
            continue
        finite = np.isfinite(values)
        # Conditional reach: sample only eligible questions; other targets retain all.
        d = (
            draws
            if finite.all()
            else np.random.default_rng(seed).integers(finite.sum(), size=(samples, finite.sum()))
        )
        ci = studentized(values, d, bounds)
        if ci is None:
            e.update(
                available=False,
                reason="Degenerate bootstrap studentization; not silently discarded",
            )
        else:
            e.update(ci95=ci, method="question_bootstrap_t")
    c = result["cost"]
    if c["available"]:
        delta = np.asarray(snapshot_cost) - np.asarray(full_cost)
        ci = studentized(delta, draws)
        # Ratio uses its own resampled numerator/denominator and influence SE.
        ref, snap = np.asarray(full_cost), np.asarray(snapshot_cost)
        bc, bt = ref[draws], snap[draws]
        ratios = bt.mean(axis=1) / bc.mean(axis=1)
        boot_se = ((bt - ratios[:, None] * bc) / bc.mean(axis=1)[:, None]).std(
            axis=1, ddof=1
        ) / np.sqrt(n)
        se = float(((snap - c["ratio"] * ref) / ref.mean()).std(ddof=1) / np.sqrt(n))
        if ci is None or np.any(boot_se < 1e-14):
            c.update(available=False, reason="Degenerate bootstrap studentization")
        else:
            lo, hi = np.quantile((ratios - c["ratio"]) / boot_se, [0.025, 0.975])
            c.update(
                difference_ci95=ci,
                ratio_ci95=[max(0.0, c["ratio"] - float(hi) * se), c["ratio"] - float(lo) * se],
                method="paired_question_bootstrap_t",
            )
    result["method"] = "question_bootstrap_t"
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier", choices=["debug", "validation"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = Config()
    protocol = json.loads(Path("protocols/calibration-v3/protocol.json").read_text())
    if protocol["identity"] != config.identity():
        raise ValueError("Frozen v3 protocol differs; create a new version")
    # Scoped offline adapter: no changes to v2 code or real-run gates.
    old = calibration.joint_analysis
    try:
        calibration.joint_analysis = analysis
        result = calibration.calibrate(config, args.output, args.tier)
    finally:
        calibration.joint_analysis = old
    result.update(
        primary_method="question_bootstrap_t",
        production_eligible=False,
        confirmation_inference_status="BLOCKED_REQUIRES_SEPARATE_PROTOCOL_REVIEW",
    )
    (args.output / "summary.json").write_text(json.dumps(result, indent=2))
    calibration.calibration_report(result, args.output)


if __name__ == "__main__":
    main()
