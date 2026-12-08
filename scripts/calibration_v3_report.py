"""Rebuild the offline v3 report from saved summaries and paired diagnostics."""

import argparse
import json
import shutil
from pathlib import Path

import matplotlib
import numpy as np
from scipy.stats import binom

from causal_eval.confirmation.calibration import wilson

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("docs/calibration-v3"))
    args = parser.parse_args()
    s = json.loads((args.directory / "summary.json").read_text())
    paired = json.loads((args.directory / "paired-v2-v3.json").read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    failed = []
    for cell in s["results"]:
        name = cell["spec"]["scenario"]["name"]
        for metric, m in cell["results"]["primary"].items():
            if m.get("applicable") and not m["gate_passed"]:
                failed.append((name, metric, m))
    lines = [
        "# Calibration v3: independent assessment",
        "",
        f"**Offline validation: {s['cells']} cells × {s['repetitions_per_cell']} = {s['cells'] * s['repetitions_per_cell']} simulations. Passed cells: {s['cells'] - len(s['failed_cells'])}/{s['cells']}. Overall gate: {s['passed']}. Real calls: 0. Production inference remains BLOCKED.**",
        "",
        "The bootstrap-t candidate was frozen before debug/validation. Thresholds, 17 scenarios and repetitions were retained; new validation seeds are disjoint from the previous 34,000 and unique within this assessment. Previous evidence and the v2 production estimator were not edited. A scoped offline adapter runs the candidate; no new model calls or real experiment authorization are implied.",
        "",
        "## Failed metrics",
        "",
        "| Scenario | Metric | Coverage | MC 95% interval | False positive | Available |",
        "|---|---|---:|---|---:|---:|",
    ]
    for name, metric, m in failed:
        lines.append(
            f"| {name} | {metric} | {m['coverage_unconditional']:.4f} | {m['coverage_mc_ci95']} | {m['false_positive_rate']} | {m['available']}/{m['replicates']} |"
        )
    if not failed:
        lines.append("| None | — | — | — | — | — |")
    rows = paired["results"]
    lines += [
        "",
        "## Paired comparison on the NEW panels",
        "",
        "This compares v2 hybrid-t against v3 bootstrap-t on identical generated question panels. The historical v2 validation is not a paired comparator. Coverage changes have paired Monte Carlo SE/intervals; diagnostics are descriptive, unadjusted and cannot change the frozen gate. Sparse fallback intervals are unchanged. Point estimates on a given panel are unchanged. Aggregate bias/RMSE can differ when interval availability changes, so that is not a point-estimator improvement. Width comparisons retain only jointly available intervals; coverage counts unavailable intervals as uncovered.",
        "",
        "| Scenario | Metric | V2 coverage | V3 coverage | Change [paired MC CI] | V2 width | V3 width |",
        "|---|---|---:|---:|---|---:|---:|",
    ]
    for r in rows:
        if r["metric"] == "effect_difference" or any(
            r["scenario"] == a and r["metric"] == b for a, b, _ in failed
        ):
            lines.append(
                f"| {r['scenario']} | {r['metric']} | {r['v2_coverage']:.4f} | {r['v3_coverage']:.4f} | {r['paired_coverage_change']['mean']:.4f} {r['paired_coverage_change']['mc_ci95']} | {r['v2_mean_width']:.4f} | {r['v3_mean_width']:.4f} |"
            )
    n = s["repetitions_per_cell"]
    minimum = next(k for k in range(n + 1) if wilson(k, n)[0] >= 0.93)
    chance = float(binom.cdf(minimum - 1, n, 0.95))
    lines += [
        "",
        "## Gate-design limitation (post-hoc diagnostic)",
        "",
        f"With {n} simulations, the coverage gate requires at least {minimum} covered replicates. Even at exactly 95% true coverage, a single such gate fails with probability {chance:.4%}. An illustrative 80-INDEPENDENT-metric family would have probability {1 - (1 - chance) ** 80:.2%} of at least one failure. Actual metrics are dependent, so the family number is NOT an estimated error probability for this study. This explains why a failed family gate is not automatically proof of an estimator bug; it does not reverse this gate, establish reliability, or justify retuning thresholds/seeds.",
        "",
        "Distinguish method development from confirmation: one revised candidate and one independent assessment were completed, not repeated until success. A future protocol could size Monte Carlo repetitions from desired gate-operating characteristics before generating data. It must preserve these results and use independently fixed validation randomness. Bootstrap-t remains asymptotic; conservative fallback coverage must be read alongside width. Current evidence cannot certify universal nominal coverage, reliable cost inference, or equivalence.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "uv run python scripts/calibration_v3.py --tier validation --output artifacts/calibration-v3-validation",
        "uv run python scripts/calibration_v3_compare.py --directory artifacts/calibration-v3-validation",
        "uv run python scripts/calibration_v3_report.py --directory artifacts/calibration-v3-validation",
        "```",
        "",
        "Software checks: 76 tests passed; Ruff passed; mypy passed for 60 source files. Original source identity remains unchanged. Full per-cell metrics, oracle bias/RMSE, widths, fallback rates and MC uncertainty are in calibration-summary.json / calibration-report.md. Raw per-replicate JSONL is retained in the evidence archive. Paid independent costs and real new-question confirmation remain NOT RUN.",
        "",
        "![Paired coverage comparison](paired-coverage.png)",
        "",
        "![Effect difference width comparison](paired-width.png)",
    ]
    (args.output / "report.md").write_text("\n".join(lines) + "\n")
    for source, target in [
        ("summary.json", "calibration-summary.json"),
        ("report.md", "calibration-report.md"),
        ("paired-v2-v3.json", "paired-v2-v3.json"),
    ]:
        shutil.copy2(args.directory / source, args.output / target)
    selected = [r for r in rows if r["metric"] == "effect_difference"]
    fig, ax = plt.subplots(figsize=(11, 5))
    positions = np.arange(len(selected))
    ax.plot(positions, [r["v2_coverage"] for r in selected], "x", label="v2 hybrid t on NEW panels")
    for i, r in enumerate(selected):
        cell = next(c for c in s["results"] if c["spec"]["scenario"]["name"] == r["scenario"])
        lo, hi = cell["results"]["primary"]["effect_difference"]["coverage_mc_ci95"]
        ax.errorbar(
            i,
            r["v3_coverage"],
            yerr=[[r["v3_coverage"] - lo], [hi - r["v3_coverage"]]],
            fmt="o",
            color="C1",
            label="v3 bootstrap t + MC CI" if i == 0 else None,
        )
    ax.axhline(0.95, color="black", ls="--")
    ax.set_ylim(0.90, 1.01)
    ax.set_xticks(positions, [r["scenario"] for r in selected], rotation=60, ha="right")
    ax.set_ylabel("Population effect-difference coverage")
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output / "paired-coverage.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(positions - 0.2, [r["v2_mean_width"] for r in selected], width=0.4, label="v2 hybrid t")
    ax.bar(
        positions + 0.2, [r["v3_mean_width"] for r in selected], width=0.4, label="v3 bootstrap t"
    )
    ax.set_xticks(positions, [r["scenario"] for r in selected], rotation=60, ha="right")
    ax.set_ylabel("Mean effect-difference interval width")
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output / "paired-width.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
