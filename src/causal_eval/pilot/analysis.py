import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from causal_eval.pilot.config import CHECKPOINTS
from causal_eval.pilot.ledger import Ledger, RecordedLedger

TERMINAL = {"complete", "failed", "blocked", "interrupted"}


def joint_bootstrap(
    records: list[dict], question_ids: list[str], samples: int = 10000, seed: int = 20261207
) -> dict:
    """One common question resample retains every prefix, method, arm and failure.

    Task-level sufficient sums/counts give exactly the same statistic as copying all
    rows of the selected questions. Failed executed branches score 0, not deletion.
    """
    rng = np.random.default_rng(seed)
    draws = rng.integers(len(question_ids), size=(samples, len(question_ids)))
    result: dict[str, Any] = {}
    boot = {}
    for method in ["full", *CHECKPOINTS]:
        rows = [r for r in records if r["method"] == method]
        if not rows or any(r["status"] not in TERMINAL for r in rows):
            result[method] = {"unavailable": "Not all scheduled runs are terminal"}
            continue
        arrays = []
        for arm in ["A", "B"]:
            sums, counts = [], []
            for qid in question_ids:
                group = [
                    r
                    for r in rows
                    if r["task_id"] == qid
                    and r["arm"] == arm
                    and (method == "full" or r["status"] != "blocked")
                ]
                sums.append(
                    sum(r.get("correct", 0) if r["status"] == "complete" else 0 for r in group)
                )
                counts.append(len(group))
            arrays.append((np.asarray(sums, dtype=float), np.asarray(counts)))
        if any(c.sum() == 0 for _, c in arrays):
            result[method] = {"unavailable": "No eligible runs in one or both arms"}
            continue
        means = [float(s.sum()) / float(c.sum()) for s, c in arrays]
        with np.errstate(invalid="ignore", divide="ignore"):
            values = [s[draws].sum(axis=1) / c[draws].sum(axis=1) for s, c in arrays]
        effects = values[1] - values[0]
        if not np.isfinite(effects).all():
            result[method] = {"unavailable": "Some question resamples contain no eligible arm"}
            continue
        boot[method] = effects
        failures = sum(r["status"] in {"failed", "interrupted"} for r in rows)
        blocked = sum(r["status"] == "blocked" for r in rows)
        # Bounds if operationally failed/blocked responses had unknown correctness.
        bounds = []
        for arm in ["A", "B"]:
            armrows = [r for r in rows if r["arm"] == arm]
            successes = sum(r.get("correct", 0) for r in armrows if r["status"] == "complete")
            unknown = sum(r["status"] != "complete" for r in armrows)
            bounds.append((successes / len(armrows), (successes + unknown) / len(armrows)))
        low, high = np.quantile(effects, [0.025, 0.975])
        result[method] = {
            "ate": means[1] - means[0],
            "a_correct": means[0],
            "b_correct": means[1],
            "ci95": [float(low), float(high)],
            "se": float(effects.std(ddof=1)),
            "task_clusters": len(question_ids),
            "scheduled_branches": len(rows),
            "runtime_failures": failures,
            "blocked": blocked,
            "failure_rate": failures / len(rows),
            "unavailable_rate": (failures + blocked) / len(rows),
            "target": "all questions; runtime failure scored incorrect"
            if method == "full"
            else "prefixes reaching this checkpoint; downstream runtime failure scored incorrect",
            "all_scheduled_failure_sensitivity_bounds": [
                bounds[1][0] - bounds[0][1],
                bounds[1][1] - bounds[0][0],
            ],
        }
    differences = {}
    full = [r for r in records if r["method"] == "full"]
    prefixes = [r for r in records if r["method"] == "prefix"]
    for cp in CHECKPOINTS:
        reference_reached = all(r.get("reached", {}).get(cp, False) for r in full)
        prefix_reached = all(r.get("reached", {}).get(cp, False) for r in prefixes)
        comparable = bool(
            full
            and prefixes
            and reference_reached
            and prefix_reached
            and cp in boot
            and "full" in boot
        )
        if not comparable:
            differences[cp] = {
                "unavailable": "Population comparability or complete-panel requirement not satisfied",
                "reference_all_reached": reference_reached,
                "prefix_all_reached": prefix_reached,
            }
            continue
        delta = boot[cp] - boot["full"]
        low, high = np.quantile(delta, [0.025, 0.975])
        estimate = result[cp]["ate"] - result["full"]["ate"]
        task_sd = float(delta.std(ddof=1) * math.sqrt(len(question_ids)))
        required = math.ceil((1.96 * task_sd / 0.02) ** 2) if task_sd > 1e-12 else None
        differences[cp] = {
            "difference": estimate,
            "ci95": [float(low), float(high)],
            "se": float(delta.std(ddof=1)),
            "target_precision_margin": 0.02,
            "precision_status": "pilot interval inside target band; no proof of equivalence"
            if low >= -0.02 and high <= 0.02
            else "insufficient evidence at ±2 percentage point target",
            "formal_sample_size_projection": required,
            "projection_assumption": "independent new questions, same repetitions and variance; half-width target only, not equivalence power",
            "warning": "Larger samples do not remove population mismatch or systematic bias",
        }
    return {
        "methods": result,
        "differences": differences,
        "bootstrap": {
            "unit": "question",
            "samples": samples,
            "seed": seed,
            "joint_reference_resampling": True,
            "note": "No prefix or branch is treated as an independent question",
        },
    }


def job_costs(ledger: Ledger | RecordedLedger) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for job in ledger.jobs():
        result[job["run_id"]] = {
            "usd": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "unknown_billing_attempts": 0,
            "model_calls": 0,
            "retry_attempts": 0,
            "failed_attempts": 0,
            "model_seconds": 0.0,
            "retrieval_seconds": 0.0,
            "save_seconds": 0.0,
            "restore_seconds": 0.0,
            "snapshot_bytes": 0,
            "retrieval_calls": 0,
            "wall_seconds": job.get("wall_seconds", 0.0),
        }
    for call in ledger.calls():
        c = result[call["job"]]
        c["usd"] += call["charged_estimate_usd"]
        c["model_calls"] += 1
        c["retry_attempts"] += int(call["attempt"] > 1)
        c["failed_attempts"] += int(call["status"] != "complete")
        c["model_seconds"] += call.get("duration_seconds", 0.0)
        usage = call.get("usage")
        if usage:
            for field in ["input_tokens", "output_tokens", "cached_tokens"]:
                c[field] += usage[field]
        else:
            c["unknown_billing_attempts"] += 1
    for e in ledger.events():
        if e["job"] not in result:
            continue
        c = result[e["job"]]
        kind = e["kind"]
        if kind == "model" and e.get("real") is False:
            c["model_calls"] += 1
            c["model_seconds"] += e["duration_seconds"]
        if kind == "prefix_reconstruction":
            c["wall_seconds"] += e["duration_seconds"]
        if kind == "retrieval":
            c["retrieval_calls"] += 1
            c["retrieval_seconds"] += e["duration_seconds"]
        if kind in {"snapshot_save", "snapshot_restore", "snapshot_restore_failure"}:
            c["save_seconds" if kind == "snapshot_save" else "restore_seconds"] += e[
                "duration_seconds"
            ]
            if kind == "snapshot_save":
                c["snapshot_bytes"] += e["bytes"]
    return result


def sum_cost(rows: list[dict]) -> dict:
    if not rows:
        return {}
    return {key: sum(row[key] for row in rows) for key in rows[0]}


def cost_report(ledger: Ledger | RecordedLedger) -> dict:
    per_job = job_costs(ledger)
    jobs = ledger.jobs("main")
    prefix_ids = {j["run_id"] for j in jobs if j["method"] == "prefix"}
    full_ids = {j["run_id"] for j in jobs if j["method"] == "full"}
    prefix = sum_cost([per_job[k] for k in prefix_ids])
    full = sum_cost([per_job[k] for k in full_ids])
    snapshot_ids = {j["run_id"] for j in jobs if j["method"] in CHECKPOINTS}
    snapshot = sum_cost([per_job[k] for k in prefix_ids | snapshot_ids])
    by_cp = {}
    calls, events = ledger.calls(), ledger.events()
    for depth, cp in enumerate(CHECKPOINTS):
        branches = [j for j in jobs if j["method"] == cp]
        suffix = sum_cost([per_job[j["run_id"]] for j in branches])
        selected_calls = [
            c
            for c in calls
            if c["job"] in prefix_ids
            and c["stage"] in ({"plan"} if depth < 2 else {"plan", "read"})
        ]
        saves = [
            e
            for e in events
            if e["job"] in prefix_ids and e["kind"] == "snapshot_save" and e["checkpoint"] == cp
        ]
        steps = [
            e
            for e in events
            if e["job"] in prefix_ids and e["kind"] == "step" and e["cursor"] <= depth + 1
        ]
        prefix_usd = sum(c["charged_estimate_usd"] for c in selected_calls)
        standalone = prefix_usd + suffix.get("usd", 0)
        projected = sum(per_job[j["run_id"]]["usd"] for j in branches if j["arm"] == "B")
        branch_ids = {j["run_id"] for j in branches}
        restore_attempts = sum(
            e["job"] in branch_ids and e["kind"] == "snapshot_restore_attempt" for e in events
        )
        restore_failures = sum(
            e["job"] in branch_ids and e["kind"] == "snapshot_restore_failure" for e in events
        )
        prefix_retrievals = [
            e
            for e in events
            if e["job"] in prefix_ids
            and e["kind"] == "retrieval"
            and depth >= 1
            and e["step"] == "retrieval1"
        ]
        fixture_models = [
            e
            for e in events
            if e["job"] in prefix_ids
            and e["kind"] == "model"
            and e.get("real") is False
            and e["stage"] in ({"plan"} if depth < 2 else {"plan", "read"})
        ]
        by_cp[cp] = {
            "standalone_model_calls": suffix.get("model_calls", 0)
            + len(selected_calls)
            + len(fixture_models),
            "standalone_retrieval_calls": suffix.get("retrieval_calls", 0) + len(prefix_retrievals),
            "standalone_input_tokens": suffix.get("input_tokens", 0)
            + sum((c.get("usage") or {}).get("input_tokens", 0) for c in selected_calls),
            "standalone_output_tokens": suffix.get("output_tokens", 0)
            + sum((c.get("usage") or {}).get("output_tokens", 0) for c in selected_calls),
            "standalone_cached_tokens": suffix.get("cached_tokens", 0)
            + sum((c.get("usage") or {}).get("cached_tokens", 0) for c in selected_calls),
            "standalone_model_seconds": suffix.get("model_seconds", 0)
            + sum(c.get("duration_seconds", 0) for c in selected_calls + fixture_models),
            "standalone_retrieval_seconds": suffix.get("retrieval_seconds", 0)
            + sum(e["duration_seconds"] for e in prefix_retrievals),
            "standalone_save_seconds": sum(e["duration_seconds"] for e in saves),
            "standalone_restore_seconds": suffix.get("restore_seconds", 0),
            "restore_attempts": restore_attempts,
            "restore_failures": restore_failures,
            "restore_failure_rate": restore_failures / restore_attempts
            if restore_attempts
            else None,
            "suffix": suffix,
            "shared_prefix_allocation_usd": prefix.get("usd", 0) / 3,
            "first_campaign_allocated_usd": suffix.get("usd", 0) + prefix.get("usd", 0) / 3,
            "standalone_measured_component_usd": standalone,
            "standalone_prefix_model_calls": len(selected_calls),
            "standalone_snapshot_bytes": sum(e["bytes"] for e in saves),
            "standalone_wall_seconds_projection": sum(e["duration_seconds"] for e in steps + saves)
            + suffix.get("wall_seconds", 0),
            "additional_candidate_projection_usd": projected,
            "projection_rule": "one new treatment continuation per existing prefix, existing A retained; use observed B cost as proxy; no prefix regeneration",
            "candidate_projection_is_estimate": True,
        }
    return {
        "full": full,
        "common_prefix_once": prefix,
        "snapshot_first_campaign": snapshot,
        "by_checkpoint": by_cp,
        "all_stages_total": sum_cost(list(per_job.values())),
        "allocation": "actual combined campaign: charge every shared prefix once; allocate 1/3 to each checkpoint only for additive bookkeeping. Standalone costs truncate measured prefix stages and retain only selected checkpoint save.",
        "token_totals": "Known usage only; missing usage is unknown, not zero. See unknown_billing_attempts and raw calls.",
        "billing": "provider token usage × fixed public price; estimates, not actual invoices. Unknown/failed requests conservatively retain full reservation. Cached tokens are a subset of input, not added again.",
        "timing": "Standalone elapsed time is a component-based projection, not a measured separate campaign; end-to-end wall_seconds includes instrumentation.",
        "per_job": per_job,
    }


def restoration_report(ledger: Ledger | RecordedLedger) -> dict:
    jobs = [j for j in ledger.jobs("recovery") if j["method"] == "recovery"]
    result = {}
    for cp in CHECKPOINTS:
        rows = [j for j in jobs if j["checkpoint"] == cp]
        values: dict[str, Any] = {}
        for kind in ["normal", "restored"]:
            subset = [j for j in rows if j["kind"] == kind]
            values[kind] = {
                "runs": len(subset),
                "correct": sum(j.get("correct", 0) for j in subset),
                "pending": sum(j["status"] not in TERMINAL for j in subset),
                "failures": sum(
                    j["status"] in {"failed", "blocked", "interrupted"} for j in subset
                ),
                "call_patterns": [
                    [e["step"] for e in ledger.events(j["run_id"]) if e["kind"] == "step"]
                    for j in subset
                ],
                "accuracy": sum(j.get("correct", 0) for j in subset) / len(subset)
                if subset and all(j["status"] in TERMINAL for j in subset)
                else None,
                "answer_frequencies": dict(
                    Counter(
                        j.get("grading", {}).get("normalized_answer", "<failed>") for j in subset
                    )
                ),
            }
        values["paired_input_state_matches"] = sum(
            len(pair) == 2
            and pair[0].get("input_state_hash") is not None
            and pair[0].get("input_state_hash") == pair[1].get("input_state_hash")
            for qid in {j["task_id"] for j in rows}
            if (pair := [j for j in rows if j["task_id"] == qid])
        )
        pairs = [
            [j for j in rows if j["task_id"] == qid] for qid in sorted({j["task_id"] for j in rows})
        ]
        differences = [
            next((j.get("correct", 0) for j in pair if j["kind"] == "restored"), 0)
            - next((j.get("correct", 0) for j in pair if j["kind"] == "normal"), 0)
            for pair in pairs
            if len(pair) == 2 and all(j["status"] in TERMINAL for j in pair)
        ]
        if len(differences) >= 2:
            rng = np.random.default_rng(ledger.manifest["protocol"]["seed"])
            draws = np.asarray(differences)[
                rng.integers(len(differences), size=(10000, len(differences)))
            ].mean(axis=1)
            values["accuracy_difference_restored_minus_normal"] = {
                "estimate": float(np.mean(differences)),
                "ci95": np.quantile(draws, [0.025, 0.975]).tolist(),
                "task_pairs": len(differences),
                "interpretation": "descriptive pilot uncertainty; no distributional equivalence claim",
            }
        restore_events = [
            e
            for e in ledger.events()
            if e.get("checkpoint") == cp and any(e["job"] == j["run_id"] for j in rows)
        ]
        attempts = sum(e["kind"] == "snapshot_restore_attempt" for e in restore_events)
        failures = sum(e["kind"] == "snapshot_restore_failure" for e in restore_events)
        values["snapshot_load_failure_rate"] = failures / attempts if attempts else None
        values["snapshot_load_attempts"] = attempts
        result[cp] = values
    return {
        "by_checkpoint": result,
        "gate": ledger.meta("recovery_gate"),
        "interpretation": "Real APIs may vary; correctness counts/call patterns describe 10 pairs, not distributional equivalence. No accessible remote RNG restoration is claimed.",
    }


def analyze(ledger: Ledger | RecordedLedger, destination: Path) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    real = ledger.manifest["backend"] == "real"
    qids = ledger.manifest["dataset"]["question_ids"]
    jobs = ledger.jobs("main")
    expected = 300 + 150 + 900
    complete_panel = len(jobs) == expected and all(j["status"] in TERMINAL for j in jobs)
    effects: dict[str, Any] = (
        joint_bootstrap(
            jobs,
            qids,
            ledger.manifest["protocol"]["bootstrap_samples"],
            seed=ledger.manifest["protocol"]["seed"],
        )
        if complete_panel
        else {
            "methods": {},
            "differences": {},
            "unavailable": "Full 50-question scheduled panel has not finished",
        }
    )
    costs = cost_report(ledger)
    reach = {
        cp: {
            "prefixes_scheduled": sum(j["method"] == "prefix" for j in jobs),
            "prefixes_reached": sum(
                j["method"] == "prefix" and j.get("reached", {}).get(cp, False) for j in jobs
            ),
            "full_runs_reached": sum(
                j["method"] == "full" and j.get("reached", {}).get(cp, False) for j in jobs
            ),
            "reasons": [
                {"run_id": j["run_id"], "error": j.get("error"), "status": j["status"]}
                for j in jobs
                if j["method"] == "prefix" and not j.get("reached", {}).get(cp, False)
            ],
        }
        for cp in CHECKPOINTS
    }
    for cp, info in reach.items():
        info["prefix_reach_rate"] = (
            info["prefixes_reached"] / info["prefixes_scheduled"]
            if info["prefixes_scheduled"]
            else None
        )
        info["full_reach_rate"] = info["full_runs_reached"] / 300 if jobs else None
    report = {
        "status": "real pilot finished" if real and complete_panel else "REAL PILOT NOT COMPLETED",
        "backend": ledger.manifest["backend"],
        "complete_main_panel": complete_panel,
        "scheduled_main_records": len(jobs),
        "effects": effects,
        "costs": costs,
        "checkpoint_reach": reach,
        "restoration": restoration_report(ledger),
        "budget_precision": "Exploratory sample-size projection uses new independent questions, not repeated branches. No reliable budget/precision curve from a single pilot allocation.",
        "claims": "Correctness checks, pilot findings and formal-study hypotheses are separate. No statistical equivalence claim.",
        "manifest": ledger.manifest,
    }
    if not real:
        report["effects"]["warning"] = (
            "OFFLINE FIXTURE ONLY: these scores are not real-model evidence; no formal-study budget/sample-size inference permitted"
        )
        for delta in report["effects"].get("differences", {}).values():
            delta.pop("formal_sample_size_projection", None)
            delta["precision_status"] = "OFFLINE FIXTURE: not inferential evidence"
    else:
        for cp, delta in effects.get("differences", {}).items():
            n = delta.get("formal_sample_size_projection")
            if n:
                per_question = (
                    costs["full"].get("usd", 0)
                    + costs["by_checkpoint"][cp]["standalone_measured_component_usd"]
                ) / 50
                delta["formal_budget_projection_usd"] = n * per_question
    (destination / "analysis.json").write_text(json.dumps(report, indent=2))
    write_report(report, destination)
    plot_report(report, destination)
    return report


def write_report(report: dict, destination: Path) -> None:
    lines = [
        "# Pilot v1 report",
        "",
        f"Status: **{report['status']}**; backend: **{report['backend']}**",
        "",
        "No equivalence conclusion. Offline fixtures never substitute for real answers.",
        "",
        "| Method | ATE | 95% CI | Failure rate | Cost USD (estimate) |",
        "|---|---:|---|---:|---:|",
    ]
    effects = report["effects"].get("methods", {})
    for method in ["full", *CHECKPOINTS]:
        e = effects.get(method, {})
        c = (
            report["costs"]["full"].get("usd", 0)
            if method == "full"
            else report["costs"]["by_checkpoint"][method]["standalone_measured_component_usd"]
        )
        lines.append(
            f"| {method} | {e.get('ate', 'not run')} | {e.get('ci95', 'unavailable')} | {e.get('failure_rate', 'unavailable')} | {c:.6f} |"
        )
    lines += [
        "",
        "## Effect differences",
        "",
        json.dumps(report["effects"].get("differences", {}), indent=2),
        "",
        "## Reach, failures and cost allocation",
        "",
        "Full detail, blocked/pending runs, failure bounds, reach reasons, token/cache accounting, save/restore time and candidate reuse projections: analysis.json.",
        "",
        report["costs"]["allocation"],
        "",
        report["costs"]["billing"],
        "",
        report["budget_precision"],
        "",
        "## Limits",
        "",
        "- Fixed pooled HotpotQA candidate corpus; not full-Wikipedia performance.",
        "- Failure scored incorrect for full-run ITT; snapshot effects are conditional on boundary reach.",
        "- Method differences are withheld whenever prefix/full boundary reach populations cannot be guaranteed comparable.",
        "- Small 10-question recovery checks do not establish equality of stochastic model distributions.",
        "- Precision target ±0.02 is prospective planning guidance, not a test proving equivalence.",
        "- Real calls are not run until explicit paid approval; consult backend and raw records.",
        "",
    ]
    (destination / "report.md").write_text("\n".join(lines))


def plot_report(report: dict, destination: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    label = "REAL MODEL" if report["backend"] == "real" else "OFFLINE FIXTURE — NOT REAL RESULTS"
    fig, ax = plt.subplots(figsize=(8, 4))
    plotted = False
    for i, cp in enumerate(CHECKPOINTS):
        d = report["effects"].get("differences", {}).get(cp, {})
        if "difference" in d:
            lo, hi = d["ci95"]
            value = d["difference"]
            ax.errorbar(
                i, value, yerr=[[max(0, value - lo)], [max(0, hi - value)]], fmt="o", capsize=4
            )
            # Also draw the actual interval if percentile bounds do not bracket the point.
            ax.vlines(i, lo, hi)
            plotted = True
    ax.axhspan(-0.02, 0.02, alpha=0.15, color="gray", label="±2 pp planning target")
    ax.axhline(0, color="black", linewidth=0.7)
    if not plotted:
        ax.text(
            0.5,
            0.6,
            "Real experiment not completed; no effect estimates",
            ha="center",
            transform=ax.transAxes,
        )
    ax.set_xticks(range(3), CHECKPOINTS)
    ax.set_ylabel("Snapshot ATE − full-run ATE")
    ax.set_title(label)
    fig.tight_layout()
    fig.savefig(destination / "effect_differences.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4))
    values = [report["costs"]["full"].get("usd", 0)] + [
        report["costs"]["by_checkpoint"][cp]["standalone_measured_component_usd"]
        for cp in CHECKPOINTS
    ]
    ax.bar(["full", *CHECKPOINTS], values)
    ax.set_ylabel("USD estimate; standalone component costs")
    ax.set_title(label)
    fig.tight_layout()
    fig.savefig(destination / "costs.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.axis("off")
    ax.text(
        0.5,
        0.5,
        "No reliable budget–precision curve from one pilot allocation.\nUse question-cluster variance for exploratory planning only.",
        ha="center",
        va="center",
    )
    ax.set_title(label)
    fig.tight_layout()
    fig.savefig(destination / "budget_precision.png", dpi=160)
    plt.close(fig)
