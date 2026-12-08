"""Paired diagnostic, never changes frozen v3 intervals or production eligibility."""

import argparse
import json
from pathlib import Path

import numpy as np

from causal_eval.confirmation.calibration import generate, scenarios, wilson
from causal_eval.confirmation.statistics import joint_analysis


def mc(values):
    x = np.asarray(values, float)
    se = float(x.std(ddof=1) / np.sqrt(len(x)))
    return {
        "mean": float(x.mean()),
        "mc_se": se,
        "mc_ci95": [float(x.mean() - 1.96 * se), float(x.mean() + 1.96 * se)],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    summary = json.loads((args.directory / "summary.json").read_text())
    output = []
    for s in scenarios():
        agg = {}
        path = args.directory / f"{s.name}.jsonl"
        for line in path.open():
            r = json.loads(line)
            p = generate(s, r["generation_seed"])
            # Two auxiliary percentile draws suffice: v2 primary intervals do not depend on them.
            v2 = joint_analysis(
                p["full"],
                p["snapshot"],
                p["full_cost"],
                p["snapshot_cost"],
                p["comparable"],
                2,
                r["generation_seed"] ^ 0x45A71,
            )
            for metric, e in r["primary"].items():
                if metric == "effect_difference" and not p["comparable"]:
                    continue
                if metric.startswith("cost_"):
                    e2 = {
                        "available": v2["cost"]["available"],
                        "ci95": v2["cost"].get(
                            "difference_ci95" if metric == "cost_difference" else "ratio_ci95"
                        ),
                    }
                else:
                    e2 = v2[metric]
                truth = p["oracle"][metric]
                a = agg.setdefault(
                    metric,
                    {
                        "covered_v2": [],
                        "covered_v3": [],
                        "width_delta": [],
                        "width2": [],
                        "width3": [],
                    },
                )
                covers = []
                for label, estimate in [("v2", e2), ("v3", e)]:
                    covered = int(
                        estimate["available"]
                        and estimate["ci95"][0] - 1e-12 <= truth <= estimate["ci95"][1] + 1e-12
                    )
                    a[f"covered_{label}"].append(covered)
                    covers.append(covered)
                if e["available"] and e2["available"]:
                    w3 = e["ci95"][1] - e["ci95"][0]
                    w2 = e2["ci95"][1] - e2["ci95"][0]
                    a["width_delta"].append(w3 - w2)
                    a["width2"].append(w2)
                    a["width3"].append(w3)
        for metric, a in agg.items():
            n = len(a["covered_v2"])
            output.append(
                {
                    "scenario": s.name,
                    "metric": metric,
                    "replicates": n,
                    "v2_coverage": float(np.mean(a["covered_v2"])),
                    "v2_coverage_mc_ci95": wilson(sum(a["covered_v2"]), n),
                    "v3_coverage": float(np.mean(a["covered_v3"])),
                    "paired_coverage_change": mc(
                        np.array(a["covered_v3"]) - np.array(a["covered_v2"])
                    ),
                    "paired_width_change": mc(a["width_delta"]) if a["width_delta"] else None,
                    "v2_mean_width": float(np.mean(a["width2"])),
                    "v3_mean_width": float(np.mean(a["width3"])),
                }
            )
        print(s.name, flush=True)
    (args.directory / "paired-v2-v3.json").write_text(
        json.dumps(
            {
                "diagnostic_only": True,
                "primary_spec_unchanged": True,
                "results": output,
                "passed": summary["passed"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
