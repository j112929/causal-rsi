"""Offline finite-sample bounded-contrast baseline; never unlocks paid runs."""

import argparse
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from causal_eval.confirmation.calibration import generate, scenarios, wilson
from causal_eval.pilot.config import digest
from causal_eval.pilot.runner import source_identity


def interval(values, bounds, alpha=0.05):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("At least two finite independent question contrasts required")
    a, b = bounds
    if not a < b or not 0 < alpha < 1 or np.any(x < a) or np.any(x > b):
        raise ValueError("Invalid fixed support or alpha")
    n = len(x)
    variance = float(x.var(ddof=1))
    log = float(np.log(4 / alpha))
    half = float(np.sqrt(2 * variance * log / n) + 7 * (b - a) * log / (3 * (n - 1)))
    mean = float(x.mean())
    return {
        "available": True,
        "estimate": mean,
        "variance": variance,
        "ci95": [max(a, mean - half), min(b, mean + half)],
        "half_width_unclipped": half,
        "n_questions": n,
        "method": "two_sided_empirical_bernstein",
        "assumptions": "iid question clusters, fixed bounded contrast, fixed sample size; pointwise not simultaneous",
    }


def grid():
    return scenarios() + [
        replace(scenarios()[0], name="precision_n600", n=600),
        replace(scenarios()[6], name="precision_high_correlation_n600", n=600),
    ]


def identity():
    return {
        "version": "calibration-v4",
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "source_hash": source_identity()["source_hash"],
        "validation_seed": 28261208,
        "debug_seed": 27261208,
        "validation_repetitions": 5000,
        "debug_repetitions": 30,
        "alpha": 0.05,
        "coverage_wilson_lower_min": 0.93,
        "null_fpr_wilson_upper_max": 0.07,
        "precision_full_width_max": 0.04,
        "precision_fraction_required": 0.9,
        "precision_gate_scenarios": ["precision_n600", "precision_high_correlation_n600"],
        "scenarios": [asdict(s) for s in grid()],
        "production_eligible": False,
        "cost_inference": "NOT VALIDATED; no bounded cost population assumed",
    }


def cell(s, spec, dest, tier):
    raw = dest / f"{s.name}.jsonl"
    result_path = dest / f"{s.name}.json"
    cell_spec = {**spec, "scenario": asdict(s), "tier": tier}
    spec_hash = digest(cell_spec)
    if result_path.exists():
        cached = json.loads(result_path.read_text())
        if cached["spec_hash"] != spec_hash:
            raise ValueError("Changed spec; use new version/output")
        return cached
    previous = []
    if raw.exists():
        lines = raw.read_text().splitlines(keepends=True)
        for i, line in enumerate(lines):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                if i != len(lines) - 1:
                    raise ValueError("Interior corruption") from None
                raw.write_text("".join(lines[:i]))
                break
            if r["spec_hash"] != spec_hash or r["replicate"] != i:
                raise ValueError("Spec/order mismatch")
            previous.append(r)
    reps = spec["validation_repetitions"] if tier == "validation" else spec["debug_repetitions"]
    seed = spec["validation_seed"] if tier == "validation" else spec["debug_seed"]
    index = next(i for i, g in enumerate(grid()) if g.name == s.name)
    with raw.open("a") as f:
        for i in range(len(previous), reps):
            # Namespaced 64-bit seed avoids the old uint32 birthday-collision scale.
            rep_seed = int(
                np.random.SeedSequence([seed, index, i]).generate_state(1, dtype=np.uint64)[0]
            )
            p = generate(s, rep_seed)
            estimates = {}
            for name, x, bounds in [
                ("full_ate", p["full"], (-1, 1)),
                ("snapshot_ate", p["snapshot"], (-1, 1)),
                ("effect_difference", p["snapshot"] - p["full"], (-2, 2)),
            ]:
                if name == "effect_difference" and not p["comparable"]:
                    estimates[name] = {
                        "available": False,
                        "reason": "Noncomparable reach populations",
                    }
                    continue
                # Conditional estimand is the mean over eligible question clusters.
                eligible = x[np.isfinite(x)]
                estimates[name] = (
                    interval(eligible, bounds)
                    if len(eligible) >= 2
                    else {"available": False, "reason": "Fewer than two eligible question clusters"}
                )
            row = {
                "replicate": i,
                "generation_seed": rep_seed,
                "spec_hash": spec_hash,
                "oracle": p["oracle"],
                "sample_conditional_oracle": p["sample_conditional_oracle"],
                "comparable": p["comparable"],
                "failure_counts": p["failure_counts"],
                "primary": estimates,
            }
            f.write(json.dumps(row) + "\n")
            f.flush()
            previous.append(row)
    metrics = {}
    for name in ["full_ate", "snapshot_ate", "effect_difference"]:
        rows = [r for r in previous if name != "effect_difference" or r["comparable"]]
        if not rows:
            metrics[name] = {"applicable": False, "reason": "Noncomparable populations; withheld"}
            continue
        errors = []
        widths = []
        halves = []
        covered = 0
        nulls = 0
        rejected = 0
        for r in rows:
            e = r["primary"][name]
            truth = r["oracle"][name]
            if not e["available"]:
                continue
            lo, hi = e["ci95"]
            errors.append(e["estimate"] - truth)
            widths.append(hi - lo)
            halves.append(e["half_width_unclipped"])
            covered += int(lo - 1e-12 <= truth <= hi + 1e-12)
            if abs(truth) < 1e-12:
                nulls += 1
                rejected += int(not lo <= 0 <= hi)
        n = len(rows)
        ci = wilson(covered, n)
        fpr_ci = wilson(rejected, nulls) if nulls else None
        bias = float(np.mean(errors)) if errors else float("inf")
        bias_se = (
            float(np.std(errors, ddof=1) / np.sqrt(len(errors)))
            if len(errors) > 1
            else float("inf")
        )
        metrics[name] = {
            "applicable": True,
            "replicates": n,
            "available": len(errors),
            "coverage": covered / n,
            "coverage_mc_ci95": ci,
            "false_positive_rate": rejected / nulls if nulls else None,
            "false_positive_mc_ci95": fpr_ci,
            "bias": bias,
            "bias_mc_se": bias_se,
            "rmse": float(np.sqrt(np.mean(np.square(errors)))),
            "mean_width": float(np.mean(widths)),
            "width_q90": float(np.quantile(widths, 0.9)),
            "mean_unclipped_half_width": float(np.mean(halves)),
            "precision_fraction": float(np.mean(np.asarray(halves) <= 0.02)),
            "coverage_gate": len(errors) == n
            and ci[0] >= 0.93
            and (fpr_ci is None or fpr_ci[1] <= 0.07)
            and abs(bias) <= max(0.01, 3 * bias_se),
        }
    result = {
        "scenario": asdict(s),
        "spec_hash": spec_hash,
        "metrics": metrics,
        "coverage_gate": all(m.get("coverage_gate", True) for m in metrics.values()),
        "population_guard": all(
            not r["primary"]["effect_difference"]["available"]
            for r in previous
            if not r["comparable"]
        ),
    }
    result_path.write_text(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier", choices=["debug", "validation"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = identity()
    if json.loads(Path("protocols/calibration-v4/protocol.json").read_text())["identity"] != spec:
        raise ValueError("Frozen protocol mismatch")
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for s in grid():
        r = cell(s, spec, args.output, args.tier)
        results.append(r)
        print(json.dumps({"cell": s.name, "coverage_gate": r["coverage_gate"]}), flush=True)
    precision = all(
        r["metrics"]["effect_difference"]["precision_fraction"] >= 0.9
        for r in results
        if r["scenario"]["name"] in spec["precision_gate_scenarios"]
    )
    summary = {
        "version": "calibration-v4",
        "tier": args.tier,
        "identity": spec,
        "real_calls": 0,
        "results": results,
        "coverage_gate": args.tier == "validation"
        and all(r["coverage_gate"] and r["population_guard"] for r in results),
        "precision_gate": args.tier == "validation" and precision,
        "production_eligible": False,
        "cost_inference_status": "NOT VALIDATED",
        "overall_status": "BLOCKED; offline baseline only",
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
