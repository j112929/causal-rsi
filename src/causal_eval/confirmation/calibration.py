import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from causal_eval.confirmation.config import ConfirmationConfig
from causal_eval.confirmation.statistics import joint_analysis
from causal_eval.pilot.config import digest


@dataclass(frozen=True)
class Scenario:
    name: str
    n: int = 50
    repetitions: int = 3
    effect: float = 0.0
    heterogeneity: float = 0.0
    correlation: float = 0.6
    variable_prefixes: bool = False
    probability: float | None = None
    prefix_amplitude: float = 0.08
    pre_failure: bool = False
    differential_failure: bool = False
    method_bias: float = 0.0
    cost_ratio: float = 0.75


def scenarios() -> list[Scenario]:
    return [
        Scenario("null_n50"),
        Scenario("positive_n50", effect=0.15),
        Scenario("negative_n50", effect=-0.15),
        Scenario("null_n200", n=200),
        Scenario("positive_n500", n=500, effect=0.1),
        Scenario("heterogeneous", n=200, effect=0.1, heterogeneity=0.18, correlation=0.8),
        Scenario("high_prefix_correlation", correlation=0.95, prefix_amplitude=0.15),
        Scenario("unequal_prefix_counts", n=200, variable_prefixes=True, effect=0.1),
        Scenario("one_repetition", repetitions=1, effect=0.1),
        Scenario("five_repetitions", n=200, repetitions=5, effect=0.1),
        Scenario("rare_binary", n=200, probability=0.004, effect=0.002, prefix_amplitude=0),
        Scenario("borderline_sparse", n=200, probability=0.02, effect=0.01, prefix_amplitude=0),
        Scenario("near_zero_variance", probability=0.0001, prefix_amplitude=0),
        Scenario("pre_boundary_failure", n=200, pre_failure=True, effect=0.1, heterogeneity=0.1),
        Scenario("differential_runtime_failure", n=200, differential_failure=True, effect=0.1),
        Scenario("known_method_difference", n=500, effect=0.1, method_bias=0.03),
        Scenario("cost_null", n=200, cost_ratio=1.0),
    ]


def generate(s: Scenario, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    n = s.n
    r = s.repetitions
    kind = rng.integers(2, size=n)
    base = np.array([0.35, 0.60]) if s.probability is None else np.repeat(s.probability, 2)
    delta = s.effect + s.heterogeneity * np.array([-1.0, 1.0])
    reach = np.array([0.95, 0.60]) if s.pre_failure else np.ones(2)
    fa, fb = (0.02, 0.08) if s.differential_failure else (0.0, 0.0)
    sa, sb = (0.02, 0.12) if s.differential_failure else (0.0, 0.0)
    k = rng.integers(1, 6, size=n) if s.variable_prefixes else np.full(n, r)
    kmax = 5 if s.variable_prefixes else r
    full = np.empty((n, 2, r))
    full_expected = np.empty_like(full)
    full_reach = rng.random((n, 2, r)) < reach[kind, None, None]
    for arm in range(2):
        w = rng.choice([-1.0, 1.0], size=(n, r))
        p = np.clip(base[kind, None] + s.prefix_amplitude * w + arm * delta[kind, None], 0, 1)
        p *= 1 - (fb if arm else fa)
        full_expected[:, arm] = p * full_reach[:, arm]
        full[:, arm] = (rng.random((n, r)) < p) * full_reach[:, arm]
    w = rng.choice([-1.0, 1.0], size=(n, kmax))
    pa = np.clip(base[kind, None] + s.prefix_amplitude * w, 0, 1) * (1 - sa)
    pb = np.clip(
        base[kind, None] + s.prefix_amplitude * w + delta[kind, None] + s.method_bias, 0, 1
    ) * (1 - sb)
    planned = np.arange(kmax)[None, :] < k[:, None]
    present = planned & (rng.random((n, kmax)) < reach[kind, None])
    shared = rng.random((n, kmax))
    independent = rng.random((n, kmax))
    use_shared = rng.random((n, kmax)) < s.correlation
    a = (shared < pa) * present
    b = (np.where(use_shared, shared, independent) < pb) * present
    counts = present.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        snap = (b.sum(axis=1) - a.sum(axis=1)) / counts
        snap_expected = ((pb - pa) * present).sum(axis=1) / counts
    full_effect = full[:, 1].mean(axis=1) - full[:, 0].mean(axis=1)
    common_cost = 1 + 0.3 * (kind - 0.5) + rng.uniform(-0.3, 0.3, size=n)
    snapshot_cost = s.cost_ratio * common_cost + rng.uniform(-0.05, 0.05, size=n)
    # Exact population oracles enumerate task type and binary prefix mechanism.
    pfa = np.array(
        [
            np.mean(np.clip(base[j] + s.prefix_amplitude * np.array([-1.0, 1.0]), 0, 1)) * (1 - fa)
            for j in range(2)
        ]
    )
    pfb = np.array(
        [
            np.mean(np.clip(base[j] + s.prefix_amplitude * np.array([-1.0, 1.0]) + delta[j], 0, 1))
            * (1 - fb)
            for j in range(2)
        ]
    )
    psa = np.array(
        [
            np.mean(np.clip(base[j] + s.prefix_amplitude * np.array([-1.0, 1.0]), 0, 1)) * (1 - sa)
            for j in range(2)
        ]
    )
    psb = np.array(
        [
            np.mean(
                np.clip(
                    base[j] + s.prefix_amplitude * np.array([-1.0, 1.0]) + delta[j] + s.method_bias,
                    0,
                    1,
                )
            )
            * (1 - sb)
            for j in range(2)
        ]
    )
    ks = np.arange(1, 6) if s.variable_prefixes else np.array([r])
    eligible = np.array([np.mean(1 - (1 - reach[j]) ** ks) for j in range(2)])
    full_truth = float(np.mean(reach * (pfb - pfa)))
    snap_truth = float(np.sum(eligible * (psb - psa)) / eligible.sum())
    legacy_snap_truth = float(np.sum(reach * (psb - psa)) / reach.sum())
    comparable = bool(full_reach.all() and np.all(present[planned]))
    return {
        "full": full_effect,
        "snapshot": snap,
        "full_cost": common_cost,
        "snapshot_cost": snapshot_cost,
        "snapshot_a_sum": a.sum(axis=1),
        "snapshot_b_sum": b.sum(axis=1),
        "snapshot_count": counts,
        "comparable": comparable,
        "has_pre_failure": not comparable,
        "oracle": {
            "full_ate": full_truth,
            "snapshot_ate": snap_truth,
            "effect_difference": snap_truth - full_truth,
            "cost_difference": s.cost_ratio - 1,
            "cost_ratio": s.cost_ratio,
        },
        "legacy_oracle": {
            "full_ate": full_truth,
            "snapshot_ate": legacy_snap_truth,
            "effect_difference": legacy_snap_truth - full_truth,
        },
        "sample_conditional_oracle": {
            "full_ate": float(
                np.mean(full_expected[:, 1].mean(axis=1) - full_expected[:, 0].mean(axis=1))
            ),
            "snapshot_ate": float(np.nanmean(snap_expected)),
        },
        "failure_counts": {
            "full_pre_boundary": int((~full_reach).sum()),
            "prefix_pre_boundary": int((planned & ~present).sum()),
        },
        "estimand_note": "Runtime-failure probabilities are explicitly folded into the Bernoulli scored-outcome mechanism; outcomes include failures as zero. Population oracle is primary; realized-task/prefix conditional oracle is a distinct diagnostic. Legacy pools surviving prefixes, primary weights eligible questions equally.",
    }


def legacy_percentile(p: dict, samples: int, seed: int) -> dict:
    n = len(p["full"])
    draw = np.random.default_rng(seed).integers(n, size=(samples, n))
    bf = p["full"][draw].mean(axis=1)
    count = p["snapshot_count"]
    with np.errstate(invalid="ignore", divide="ignore"):
        bs = (
            p["snapshot_b_sum"][draw].sum(axis=1) - p["snapshot_a_sum"][draw].sum(axis=1)
        ) / count[draw].sum(axis=1)
    sf = float(p["full"].mean())
    ss = float((p["snapshot_b_sum"].sum() - p["snapshot_a_sum"].sum()) / count.sum())
    result = {}
    for name, point, dist in [
        ("full_ate", sf, bf),
        ("snapshot_ate", ss, bs),
        ("effect_difference", ss - sf, bs - bf),
    ]:
        if name == "effect_difference" and not p["comparable"]:
            result[name] = {
                "available": False,
                "reason": "Population mismatch: comparison withheld",
            }
        elif not np.isfinite(dist).all():
            result[name] = {"available": False, "reason": "Empty bootstrap arm"}
        else:
            result[name] = {
                "available": True,
                "estimate": point,
                "ci95": np.quantile(dist, [0.025, 0.975]).tolist(),
                "se": float(dist.std(ddof=1)),
                "method": "legacy_joint_percentile",
            }
    return result


def wilson(successes: int, total: int) -> list[float]:
    if not total:
        return [0.0, 1.0]
    z = 1.95996398454
    p = successes / total
    d = 1 + z * z / total
    center = (p + z * z / (2 * total)) / d
    half = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return [float(center - half), float(center + half)]


def simulate_cell(
    s: Scenario,
    config: ConfirmationConfig,
    repetitions: int,
    seed: int,
    destination: Path,
    tier: str,
) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    spec = {
        "scenario": asdict(s),
        "repetitions": repetitions,
        "seed": seed,
        "bootstrap_samples": config.calibration_bootstrap,
        "tier": tier,
        "protocol_hash": digest(config.identity()),
    }
    # Checkpoint identity also locks implementation, so an edited estimator cannot reuse results.
    from causal_eval.pilot.runner import source_identity

    spec["source_hash"] = source_identity()["source_hash"]
    result_path = destination / f"{s.name}.json"
    raw_path = destination / f"{s.name}.jsonl"
    if result_path.exists():
        cached = json.loads(result_path.read_text())
        if cached["spec"] != spec:
            raise ValueError("Calibration specification/source changed; use new directory")
        return cached
    previous = []
    if raw_path.exists():
        raw_lines = raw_path.read_text().splitlines(keepends=True)
        for position, line in enumerate(raw_lines):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                if position != len(raw_lines) - 1:
                    raise ValueError("Corrupt interior calibration record") from None
                raw_path.write_text("".join(raw_lines[:position]))
                break
            if row["spec_hash"] != digest(spec) or row["replicate"] != position:
                raise ValueError("Raw calibration spec/order mismatch")
            previous.append(row)
    with raw_path.open("a") as f:
        for i in range(len(previous), repetitions):
            rep_seed = int(np.random.SeedSequence([seed, i]).generate_state(1)[0])
            p = generate(s, rep_seed)
            boot_seed = rep_seed ^ 0x45A71
            primary = joint_analysis(
                p["full"],
                p["snapshot"],
                p["full_cost"],
                p["snapshot_cost"],
                p["comparable"],
                config.calibration_bootstrap,
                boot_seed,
            )
            legacy = legacy_percentile(p, config.calibration_bootstrap, boot_seed)
            metrics = {k: primary[k] for k in ["full_ate", "snapshot_ate", "effect_difference"]}
            c = primary["cost"]
            metrics["cost_difference"] = {
                "available": c["available"],
                "estimate": c.get("mean_difference"),
                "ci95": c.get("difference_ci95"),
            }
            metrics["cost_ratio"] = {
                "available": c["available"],
                "estimate": c.get("ratio"),
                "ci95": c.get("ratio_ci95"),
            }
            row = {
                "replicate": i,
                "generation_seed": rep_seed,
                "spec_hash": digest(spec),
                "oracle": p["oracle"],
                "legacy_oracle": p["legacy_oracle"],
                "sample_conditional_oracle": p["sample_conditional_oracle"],
                "comparable": p["comparable"],
                "failure_counts": p["failure_counts"],
                "primary": metrics,
                "legacy": legacy,
                "estimand_note": p["estimand_note"],
            }
            f.write(json.dumps(row) + "\n")
            f.flush()
            previous.append(row)
    summaries: dict[str, Any] = {}
    for method in ["primary", "legacy"]:
        summaries[method] = {}
        names = ["full_ate", "snapshot_ate", "effect_difference"] + (
            ["cost_difference", "cost_ratio"] if method == "primary" else []
        )
        for metric in names:
            eligible = [r for r in previous if metric != "effect_difference" or r["comparable"]]
            if not eligible:
                summaries[method][metric] = {
                    "applicable": False,
                    "reason": "All comparisons correctly withheld for pre-boundary population mismatch",
                }
                continue
            oracle_key = "oracle" if method == "primary" else "legacy_oracle"
            covered = 0
            rejected = 0
            nulls = 0
            errors = []
            widths = []
            fallback = 0
            available = 0
            for row in eligible:
                e = row[method][metric]
                truth = row[oracle_key][metric]
                if not e["available"]:
                    continue
                available += 1
                error = e["estimate"] - truth
                errors.append(error)
                lo, hi = e["ci95"]
                covered += int(lo - 1e-12 <= truth <= hi + 1e-12)
                widths.append(hi - lo)
                fallback += int(e.get("conservative_fallback", False))
                null = 1.0 if metric == "cost_ratio" else 0.0
                if abs(truth - null) < 1e-12:
                    nulls += 1
                    rejected += int(not lo <= null <= hi)
            bias_se = (
                float(np.std(errors, ddof=1) / np.sqrt(len(errors)))
                if len(errors) > 1
                else float("inf")
            )
            bias_mean = float(np.mean(errors)) if errors else float("inf")
            bias_ok = abs(bias_mean) <= max(0.01, 3 * bias_se)
            coverage = covered / len(eligible)
            ci = wilson(covered, len(eligible))
            fpr_ci = wilson(rejected, nulls) if nulls else None
            passed = (
                ci[0] >= config.coverage_lower_bound_min
                and bias_ok
                and available == len(eligible)
                and (fpr_ci is None or fpr_ci[1] <= config.false_positive_upper_bound_max)
            )
            summaries[method][metric] = {
                "applicable": True,
                "replicates": len(eligible),
                "available": available,
                "coverage_unconditional": coverage,
                "coverage_mc_ci95": ci,
                "coverage_mc_se": float(np.sqrt(coverage * (1 - coverage) / len(eligible))),
                "bias": float(np.mean(errors)) if errors else None,
                "bias_mc_se": bias_se,
                "bias_mc_ci95": [bias_mean - 1.96 * bias_se, bias_mean + 1.96 * bias_se],
                "bias_gate_passed": bias_ok,
                "rmse": float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
                "mean_width": float(np.mean(widths)) if widths else None,
                "fallback_rate": fallback / len(eligible),
                "false_positive_rate": rejected / nulls if nulls else None,
                "false_positive_mc_ci95": fpr_ci,
                "gate_passed": passed,
                "note": "Unavailable eligible intervals count as uncovered; conditional oracle is never substituted for population truth",
            }
    guard = all(
        (
            r["primary"]["effect_difference"]["available"] is False
            and r["legacy"]["effect_difference"]["available"] is False
        )
        for r in previous
        if not r["comparable"]
    )
    result = {
        "spec": spec,
        "results": summaries,
        "population_guard_passed": guard,
        "gate_passed": all(e.get("gate_passed", True) for e in summaries["primary"].values())
        and guard,
    }
    result_path.write_text(json.dumps(result, indent=2))
    return result


def calibrate(config: ConfirmationConfig, destination: Path, tier: str = "validation") -> dict:
    if tier not in {"debug", "validation"}:
        raise ValueError("Unknown tier")
    reps = config.calibration_repetitions if tier == "validation" else 30
    seed = config.calibration_seed if tier == "validation" else config.debug_seed
    results = []
    for i, s in enumerate(scenarios()):
        result = simulate_cell(s, config, reps, seed + i * 100003, destination, tier)
        results.append(result)
        print(
            json.dumps({"cell": s.name, "simulations": reps, "gate_passed": result["gate_passed"]}),
            flush=True,
        )
    gate = tier == "validation" and all(r["gate_passed"] for r in results)
    summary = {
        "tier": tier,
        "repetitions_per_cell": reps,
        "cells": len(results),
        "protocol_hash": digest(config.identity()),
        "source_hash": results[0]["spec"]["source_hash"],
        "primary_method": "hybrid_cluster_t",
        "passed": gate,
        "real_calls": 0,
        "coverage_interpretation": "Empirical validation over declared SCMs; conservative fallback may overcover; no universal coverage guarantee",
        "failed_cells": [r["spec"]["scenario"]["name"] for r in results if not r["gate_passed"]],
        "confirmation_inference_status": "eligible_pending_other_gates" if gate else "BLOCKED",
        "results": results,
    }
    (destination / "summary.json").write_text(json.dumps(summary, indent=2))
    calibration_report(summary, destination)
    return summary


def calibration_report(summary: dict, destination: Path) -> None:
    lines = [
        "# Statistical calibration",
        "",
        f"Tier: {summary['tier']}; real calls: 0; confirmation gate: {summary['passed']}",
        "",
        "Population-oracle coverage with Monte Carlo Wilson intervals. Sample-conditional truths are recorded separately, never substituted. Conservative intervals are judged for coverage and separately penalized by their reported width. No thresholds or seeds were tuned after validation.",
        "",
        "| Cell | Metric | Primary coverage [MC CI] | Legacy coverage | Primary width | Gate |",
        "|---|---|---|---|---|---|",
    ]
    plot = []
    for cell in summary["results"]:
        name = cell["spec"]["scenario"]["name"]
        for metric, p in cell["results"]["primary"].items():
            if not p.get("applicable"):
                continue
            old = cell["results"]["legacy"].get(metric, {})
            lines.append(
                f"| {name} | {metric} | {p['coverage_unconditional']:.3f} {p['coverage_mc_ci95']} | {old.get('coverage_unconditional', 'n/a')} | {p['mean_width']:.4f} | {p['gate_passed']} |"
            )
            if metric == "effect_difference":
                plot.append((name, p, old))
    lines += [
        "",
        "Failed cells: " + ", ".join(summary["failed_cells"]),
        "",
        "Any failed applicable validation cell blocks confirmatory effect inference. Debug results cannot unlock paid confirmation. Raw per-replicate records retain oracles, failures and intervals.",
    ]
    (destination / "report.md").write_text("\n".join(lines) + "\n")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(11, 5))
    for i, (name, p, old) in enumerate(plot):
        lo, hi = p["coverage_mc_ci95"]
        ax.errorbar(
            i,
            p["coverage_unconditional"],
            yerr=[[p["coverage_unconditional"] - lo], [hi - p["coverage_unconditional"]]],
            fmt="o",
            color="C0",
        )
        if old.get("applicable"):
            ax.plot(i, old["coverage_unconditional"], "x", color="C1")
    ax.axhline(0.95, color="black", ls="--")
    ax.set_xticks(range(len(plot)), [x[0] for x in plot], rotation=65, ha="right")
    ax.set_ylabel("Population effect-difference coverage")
    ax.set_ylim(0, 1.02)
    fig.tight_layout()
    fig.savefig(destination / "coverage.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(range(len(plot)), [x[1]["rmse"] for x in plot])
    ax.set_xticks(range(len(plot)), [x[0] for x in plot], rotation=65, ha="right")
    ax.set_ylabel("RMSE of population effect difference")
    fig.tight_layout()
    fig.savefig(destination / "error.png", dpi=160)
    plt.close(fig)
