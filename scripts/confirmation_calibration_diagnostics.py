"""Rebuild SE diagnostics from saved Monte Carlo records; never call a model."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.stats import t

p = argparse.ArgumentParser()
p.add_argument(
    "--directory", type=Path, default=Path("artifacts/confirmation-v2-final/calibration-validation")
)
a = p.parse_args()
summary = json.loads((a.directory / "summary.json").read_text())
results = []
seeds = []
for cell in summary["results"]:
    name = cell["spec"]["scenario"]["name"]
    n = cell["spec"]["scenario"]["n"]
    rows = [json.loads(line) for line in (a.directory / f"{name}.jsonl").read_text().splitlines()]
    seeds.extend(row["generation_seed"] for row in rows)
    for method in ["primary", "legacy"]:
        metrics = ["full_ate", "snapshot_ate", "effect_difference"] + (
            ["cost_difference", "cost_ratio"] if method == "primary" else []
        )
        for metric in metrics:
            error = []
            se = []
            for row in rows:
                e = row[method][metric]
                if not e["available"]:
                    continue
                truth = row["oracle" if method == "primary" else "legacy_oracle"][metric]
                error.append(e["estimate"] - truth)
                value = e.get("se")
                if value is None and metric.startswith("cost_"):
                    value = (e["ci95"][1] - e["ci95"][0]) / (2 * float(t.ppf(0.975, n - 1)))
                if value is not None:
                    se.append(value)
            if len(error) < 2:
                continue
            sd = float(np.std(error, ddof=1))
            mean_se = float(np.mean(se)) if se else None
            results.append(
                {
                    "scenario": name,
                    "method": method,
                    "metric": metric,
                    "replicates": len(error),
                    "empirical_error_sd": sd,
                    "mean_reported_se": mean_se,
                    "mean_se_to_empirical_sd": mean_se / sd
                    if sd > 1e-14 and mean_se is not None
                    else None,
                    "note": "SE agreement alone does not establish interval coverage; fallback bounds are not SE-based intervals",
                }
            )
out = {
    "real_calls": 0,
    "diagnostics": results,
    "generation_seeds": {
        "total": len(seeds),
        "unique": len(set(seeds)),
        "duplicate_count": len(seeds) - len(set(seeds)),
    },
    "source_hash": summary["source_hash"],
}
(a.directory / "se-diagnostics.json").write_text(json.dumps(out, indent=2))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

names = [cell["spec"]["scenario"]["name"] for cell in summary["results"]]
columns = [
    ("primary", m)
    for m in ["full_ate", "snapshot_ate", "effect_difference", "cost_difference", "cost_ratio"]
] + [("legacy", m) for m in ["full_ate", "snapshot_ate", "effect_difference"]]
heat = np.full((len(names), len(columns)), np.nan)
for r in results:
    if r["mean_se_to_empirical_sd"] is not None:
        heat[names.index(r["scenario"]), columns.index((r["method"], r["metric"]))] = r[
            "mean_se_to_empirical_sd"
        ]
fig, ax = plt.subplots(figsize=(12, 9))
im = ax.imshow(heat, vmin=0.7, vmax=1.3, cmap="coolwarm", aspect="auto")
ax.set_yticks(range(len(names)), names)
ax.set_xticks(range(len(columns)), [f"{m}\n{k}" for m, k in columns], rotation=65, ha="right")
for i in range(len(names)):
    for j in range(len(columns)):
        if np.isfinite(heat[i, j]):
            ax.text(j, i, f"{heat[i, j]:.2f}", ha="center", va="center", fontsize=7)
fig.colorbar(im, ax=ax, label="Mean reported SE / Monte Carlo SD")
fig.tight_layout()
fig.savefig(a.directory / "standard-errors.png", dpi=160)
plt.close(fig)
print(json.dumps({"diagnostics": len(results), "seeds": out["generation_seeds"]}))
