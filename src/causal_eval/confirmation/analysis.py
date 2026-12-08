import json
from pathlib import Path
from typing import Any

import numpy as np

from causal_eval.confirmation.statistics import joint_analysis
from causal_eval.pilot.analysis import TERMINAL, job_costs, sum_cost
from causal_eval.pilot.ledger import RecordedLedger


def analyze(raw: Path, destination: Path, calibration: dict | None = None) -> dict:
    ledger = RecordedLedger(raw)
    config = ledger.manifest["protocol"]
    destination.mkdir(parents=True, exist_ok=True)
    costs = job_costs(ledger)
    report: dict[str, Any] = {
        "backend": ledger.manifest["backend"],
        "manifest": ledger.manifest,
        "real_execution": "NOT RUN" if ledger.manifest["backend"] != "real" else "See phase status",
        "primary_estimand": "equal-question mean contrast; equals pooled ATE in the balanced complete design",
        "calibration_passed": bool(calibration and calibration.get("passed")),
        "phases": {},
        "claims": "Precision research, not equivalence certification; fixed enlarged corpus is a new setting",
    }
    for phase, ids in ledger.manifest["dataset"]["cohorts"].items():
        rows = ledger.jobs(phase)
        complete = len(rows) == len(ids) * 15 and all(r["status"] in TERMINAL for r in rows)
        summary: dict[str, Any] = {
            "scheduled_questions": len(ids),
            "expected_jobs": len(ids) * 15,
            "observed_jobs": len(rows),
            "complete_panel": complete,
            "status_counts": {
                s: sum(r["status"] == s for r in rows) for s in sorted({r["status"] for r in rows})
            },
            "costs_so_far": sum_cost([costs[r["run_id"]] for r in rows]),
            "method_order": ledger.meta(phase + "_method_order"),
            "statistical_findings": "UNAVAILABLE until complete; no missing jobs counted as outcomes",
        }
        report["phases"][phase] = summary
        if not complete:
            continue
        full, snapshot, fc, sc = [], [], [], []
        comparability = True
        reach = []
        for qid in ids:
            q = [r for r in rows if r["task_id"] == qid]
            f = [r for r in q if r["method"] == "full"]
            p = [r for r in q if r["method"] == "prefix"]
            if len(f) != 6 or len(p) != 3:
                raise ValueError("Broken schedule")
            means = []
            for arm in ["A", "B"]:
                a = [r for r in f if r["arm"] == arm]
                if len(a) != 3:
                    raise ValueError("Unbalanced reference assignment")
                means.append(
                    sum(r.get("correct", 0) if r["status"] == "complete" else 0 for r in a) / 3
                )
            full.append(means[1] - means[0])
            available = {r["prefix_id"] for r in p if r.get("reached", {}).get("after_read", False)}
            branch = [r for r in q if r["method"] == "after_read" and r["prefix_id"] in available]
            if available:
                a = [r for r in branch if r["arm"] == "A"]
                b = [r for r in branch if r["arm"] == "B"]
                if len(a) != len(available) or len(b) != len(available):
                    raise ValueError("Incomplete paired branches")
                snapshot.append(
                    sum(r.get("correct", 0) if r["status"] == "complete" else 0 for r in b) / len(b)
                    - sum(r.get("correct", 0) if r["status"] == "complete" else 0 for r in a)
                    / len(a)
                )
            else:
                snapshot.append(float("nan"))
            same = len(available) == 3 and all(
                r.get("reached", {}).get("after_read", False) for r in f
            )
            comparability &= same
            fc.append(sum(costs[r["run_id"]]["usd"] for r in f))
            sc.append(sum(costs[r["run_id"]]["usd"] for r in q if r["method"] != "full"))
            reach.append(
                {
                    "task_id": qid,
                    "reference_reached": sum(
                        r.get("reached", {}).get("after_read", False) for r in f
                    ),
                    "prefixes_reached": len(available),
                    "scheduled_prefixes": 3,
                    "reasons": [
                        {"run_id": r["run_id"], "error": r.get("error"), "status": r["status"]}
                        for r in p
                        if r["prefix_id"] not in available
                    ],
                }
            )
        findings = joint_analysis(
            np.asarray(full),
            np.asarray(snapshot),
            np.asarray(fc),
            np.asarray(sc),
            comparability,
            config["bootstrap_samples"],
            config["seed"],
        )
        primary_qualified = bool(
            calibration
            and calibration.get("passed")
            and calibration.get("tier") == "validation"
            and calibration.get("protocol_hash") == ledger.manifest["protocol_hash"]
            and calibration.get("source_hash") == ledger.manifest["source_hash"]
            and report["backend"] == "real"
        )
        summary.update(
            statistical_findings=findings,
            primary_qualified=primary_qualified,
            comparable_populations=comparability,
            reach=reach,
            execution_failures=sum(
                r["status"] in {"failed", "interrupted", "blocked"} for r in rows
            ),
            primary_status="eligible precision inference"
            if primary_qualified
            else "NOT CONFIRMATORY: fixture or calibration gate not passed",
        )
        # These are actual independent scheme executions, including all prefix/save/restore jobs.
        full_cost = sum_cost([costs[r["run_id"]] for r in rows if r["method"] == "full"])
        snap_cost = sum_cost([costs[r["run_id"]] for r in rows if r["method"] != "full"])
        prices = config["prices_per_million"]

        def no_cache(c: dict, prices=prices) -> float:
            return (
                c["input_tokens"] * prices["input"] + c["output_tokens"] * prices["output"]
            ) / 1e6

        summary["independent_cost"] = {
            "full": full_cost,
            "snapshot": snap_cost,
            "shared_prefix_allocations": False,
            "no_cache_price_normalization": {
                "full": no_cache(full_cost),
                "snapshot": no_cache(snap_cost),
                "hypothetical_not_bill": True,
            },
            "provider_cache": "Distinct method namespace + balanced method order; cache not claimed disabled",
            "setup_cost": "Shared corpus/index preparation is separately recorded in preparation-metrics.json, not silently charged to one method",
            "unknown_tokens": "Only known usage counted; unknown attempts retain reservation",
        }
        if (
            primary_qualified
            and phase == "confirmation"
            and findings["effect_difference"]["available"]
        ):
            e = findings["effect_difference"]
            half = (e["ci95"][1] - e["ci95"][0]) / 2
            summary["precision_status"] = {
                "half_width": half,
                "target": 0.02,
                "met": half <= 0.02,
                "interpretation": "half-width target only; interval inside ±.02 is not guaranteed and no equivalence test was specified",
            }
    (destination / "analysis.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    lines = [
        "# Independent after_read study",
        "",
        f"Backend: {report['backend']}; calibration passed: {report['calibration_passed']}",
        "",
        "Old pilot is excluded. No fixture result is real-model evidence. No equivalence claim.",
        "",
        "| Phase | Questions | Panel complete | Primary qualification |",
        "|---|---:|---|---|",
    ]
    for name, s in report["phases"].items():
        lines.append(
            f"| {name} | {s['scheduled_questions']} | {s['complete_panel']} | {s.get('primary_status', 'NOT RUN')} |"
        )
    lines += [
        "",
        "Full numerical intervals, denominators, costs/cache, failures and reach reasons are in analysis.json.",
        "The three phases are disjoint; no selection or sample-size change is triggered by observed effects.",
    ]
    (destination / "report.md").write_text("\n".join(lines) + "\n")
    plots(report, destination)
    return report


def plots(report: dict, destination: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    any_result = False
    for i, (phase, s) in enumerate(report["phases"].items()):
        f = s.get("statistical_findings")
        if not isinstance(f, dict):
            continue
        d = f["effect_difference"]
        if d["available"]:
            axes[0].scatter(i, d["estimate"])
            axes[0].vlines(i, *d["ci95"])
            any_result = True
        cost = s.get("independent_cost", {})
        if cost:
            axes[1].bar(i - 0.15, cost["full"]["usd"], 0.3, color="C0")
            axes[1].bar(i + 0.15, cost["snapshot"]["usd"], 0.3, color="C1")
    axes[0].axhspan(-0.02, 0.02, color="gray", alpha=0.15)
    axes[0].axhline(0, color="black", lw=0.7)
    for ax in axes:
        ax.set_xticks(range(3), report["phases"].keys())
    if not any_result:
        axes[0].text(0.5, 0.65, "REAL EXPERIMENT NOT RUN", ha="center", transform=axes[0].transAxes)
    axes[0].set_ylabel("Snapshot ATE − full ATE")
    axes[1].set_ylabel("Independent total USD estimate")
    label = "REAL MODEL" if report["backend"] == "real" else "OFFLINE FIXTURE — NOT REAL EVIDENCE"
    fig.suptitle(label)
    fig.tight_layout()
    fig.savefig(destination / "results.png", dpi=160)
    plt.close(fig)
