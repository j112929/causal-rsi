"""Post-hoc analytic variance sanity checks; never changes validation gates."""

import argparse
import json
from pathlib import Path

import numpy as np

p = argparse.ArgumentParser()
p.add_argument(
    "--directory", type=Path, default=Path("artifacts/confirmation-v2-final/calibration-validation")
)
a = p.parse_args()
summary = json.loads((a.directory / "summary.json").read_text())
diagnostics = json.loads((a.directory / "se-diagnostics.json").read_text())["diagnostics"]
output = []
for cell in summary["results"]:
    s = cell["spec"]["scenario"]
    n = s["n"]
    r = s["repetitions"]
    base = np.array([0.35, 0.60]) if s["probability"] is None else np.repeat(s["probability"], 2)
    delta = s["effect"] + s["heterogeneity"] * np.array([-1.0, 1.0])
    w = np.array([-1.0, 1.0])
    fa, fb = (0.02, 0.08) if s["differential_failure"] else (0.0, 0.0)
    sa, sb = (0.02, 0.12) if s["differential_failure"] else (0.0, 0.0)
    reach = np.array([0.95, 0.60]) if s["pre_failure"] else np.ones(2)
    pa = (
        np.array([np.mean(np.clip(x + s["prefix_amplitude"] * w, 0, 1)) * (1 - fa) for x in base])
        * reach
    )
    pb = (
        np.array(
            [
                np.mean(np.clip(base[j] + s["prefix_amplitude"] * w + delta[j], 0, 1)) * (1 - fb)
                for j in range(2)
            ]
        )
        * reach
    )
    mf = pb - pa
    full_variance = float(np.mean(pa * (1 - pa) + pb * (1 - pb)) / r + np.var(mf))
    analytic = {"full_ate": np.sqrt(full_variance / n)}
    if not s["pre_failure"]:
        means = []
        variances = []
        for j in range(2):
            x = np.clip(base[j] + s["prefix_amplitude"] * w, 0, 1) * (1 - sa)
            y = np.clip(base[j] + s["prefix_amplitude"] * w + delta[j] + s["method_bias"], 0, 1) * (
                1 - sb
            )
            joint = s["correlation"] * np.minimum(x, y) + (1 - s["correlation"]) * x * y
            mean = float(np.mean(y - x))
            variance = float(np.mean(x + y - 2 * joint) - mean**2)
            means.append(mean)
            variances.append(variance)
        ms = np.asarray(means)
        invk = float(np.mean(1 / np.arange(1, 6))) if s["variable_prefixes"] else 1 / r
        snapshot_variance = float(np.mean(variances) * invk + np.var(ms))
        covariance = float(np.mean((mf - mf.mean()) * (ms - ms.mean())))
        analytic["snapshot_ate"] = np.sqrt(snapshot_variance / n)
        analytic["effect_difference"] = np.sqrt(
            max(0, full_variance + snapshot_variance - 2 * covariance) / n
        )
    analytic["cost_difference"] = np.sqrt(
        ((s["cost_ratio"] - 1) ** 2 * (0.3**2 / 4 + 0.6**2 / 12) + 0.1**2 / 12) / n
    )
    for metric, value in analytic.items():
        found = next(
            d
            for d in diagnostics
            if d["scenario"] == s["name"] and d["method"] == "primary" and d["metric"] == metric
        )
        output.append(
            {
                "scenario": s["name"],
                "metric": metric,
                "analytic_sampling_sd": float(value),
                "mean_reported_se": found["mean_reported_se"],
                "mc_error_sd": found["empirical_error_sd"],
                "mean_se_over_analytic_sd": found["mean_reported_se"] / value
                if value > 1e-14
                else None,
                "gate_passed": cell["results"]["primary"][metric]["gate_passed"],
            }
        )
result = {
    "diagnostic_status": "posthoc sanity check, not a replacement validation or gate override",
    "derivation": "Law of total variance over task type; paired-prefix Bernoulli covariance rho*min(pA,pB)+(1-rho)*pA*pB; unequal independent K uses E[1/K]. Cost difference variance is (ratio-1)^2 Var(C_full)+Var(noise).",
    "source_hash": summary["source_hash"],
    "records": output,
}
(a.directory / "analytic-sanity.json").write_text(json.dumps(result, indent=2))
print(json.dumps([r for r in output if not r["gate_passed"]], indent=2))
