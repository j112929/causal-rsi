"""Independent three-method cost designs; confirmation stays explicitly blocked."""

import fcntl
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from causal_eval.pilot.agent import BOUNDARY_CURSOR, FixedAgent
from causal_eval.pilot.config import PilotConfig, digest
from causal_eval.pilot.data import score
from causal_eval.pilot.ledger import AmbiguousCall, BudgetStop, Ledger
from causal_eval.pilot.model import ModelFailure, OfflineModel, OpenAIModel
from causal_eval.pilot.runner import source_identity
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.recorder import TraceRecorder
from causal_eval.trace.store import TraceStore
from paper_research import assets
from paper_research.numeric import NumericAgent, NumericFixture, correct


def design():
    return json.loads(Path("configs/paper-study-v2/design.json").read_text())


def identity(workflow=None):
    manifest = json.loads(Path("data/paper-study-v1/manifest.json").read_text())
    for name, expected in manifest["files"].items():
        if sha256((Path("data/paper-study-v1") / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Paper dataset file differs from pinned manifest")
    paths = sorted(Path("scripts/paper_research").glob("*.py")) + [Path("scripts/paper_study.py")]
    base = {
        "config": design(),
        "runtime_source_hash": source_identity()["source_hash"],
        "scripts": {str(p): sha256(p.read_bytes()).hexdigest() for p in paths},
        "data_manifest": sha256(Path("data/paper-study-v1/manifest.json").read_bytes()).hexdigest(),
        "lock": sha256(Path("uv.lock").read_bytes()).hexdigest(),
    }

    if workflow is None:
        return {
            "rule": "workflow-scoped-v2",
            "workflows": {w: identity(w) for w in ["qa", "numeric"]},
        }
    if workflow not in {"qa", "numeric"}:
        raise ValueError("Unknown workflow")
    base["workflow"] = workflow
    if workflow == "qa":
        base["retrieval_assets"] = assets.identity()
    return base


def cells(workflow, phase):
    d = design()
    cps = d[workflow + "_checkpoints"]
    return [
        {"checkpoint": cp, "candidates": d[workflow + "_candidates"][str(c)], "repetitions": r}
        for cp in (cps[-1:] if phase == "smoke" else cps)
        for c in ([2] if phase == "smoke" else d["candidate_counts"])
        for r in ([1] if phase == "smoke" else d["prefix_repetitions"])
    ]


def load_tasks(workflow, phase):
    return json.loads(Path("data/paper-study-v1/" + workflow + ".json").read_text())["cohorts"][
        phase
    ]


def run(workflow, phase, out, backend="offline", approved=False, budget=None, proof=None):
    total_started = perf_counter()
    d = design()
    ident = identity(workflow)
    if phase == "confirmation":
        raise PermissionError(
            "BLOCKED: final estimand/N/statistical qualification and exploration decisions are pending"
        )
    if backend == "real":
        if not approved or budget is None or budget <= 0:
            raise PermissionError("New explicit paid approval and cap required")
        validation = json.loads(Path(proof).read_text()) if proof else {}
        if validation.get("identities", {}).get(workflow) != ident or not validation.get("passed"):
            raise PermissionError(
                "Current workflow-scoped v2 offline proof required; use a new version/output for changed assets"
            )
    cap = budget if budget is not None else 1
    if cap < 0:
        raise ValueError("Negative cap")
    tasks = load_tasks(workflow, phase)
    cfg = PilotConfig(version=d["version"], budget_usd=max(cap, 0.000001))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    methods = d["methods"]
    grid = cells(workflow, phase)
    schedule = []
    for qi, task in enumerate(tasks):
        for ci, cell in enumerate(grid):
            base = sorted(methods, key=lambda m: digest([ci, m]))
            shift = qi % len(base)
            order = base[shift:] + base[:shift]
            for method in order:
                for rep in range(cell["repetitions"]):
                    levels = sorted(
                        cell["candidates"], key=lambda k: digest([task["id"], ci, rep, k])
                    )
                    additions = (
                        [k for k in d[workflow + "_candidates"]["4"] if k not in levels]
                        if phase == "design" and len(levels) == 2
                        else []
                    )
                    for candidate in ([None] if method != "full" else []) + levels + additions:
                        info = {
                            "question_id": task["id"],
                            "cell": cell,
                            "method": method,
                            "rep": rep,
                            "candidate": candidate,
                            "kind": "prefix" if candidate is None else "answer",
                            "cost_scope": "reuse_increment"
                            if candidate in additions
                            else "cold_campaign",
                        }
                        info["run_id"] = digest([workflow, phase, info])
                        schedule.append(info)
    manifest = {
        **ident,
        "workflow": workflow,
        "phase": phase,
        "backend": backend,
        "schedule": schedule,
    }
    retriever = assets.load(ident["retrieval_assets"]) if workflow == "qa" else None
    with (out / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ledger = Ledger(out / "study.sqlite", manifest, cap)
        caps = ledger.meta("budget_history") or []
        if not caps or caps[-1] != cap:
            caps.append(cap)
            ledger.meta("budget_history", caps)
        model = (
            OpenAIModel(cfg, True)
            if backend == "real"
            else (NumericFixture() if workflow == "numeric" else OfflineModel())
        )
        store = SnapshotStore(out / "snapshots")
        versions = {"study": digest(ident), "workflow": workflow, "backend": backend}
        if workflow == "qa":
            versions["retrieval_assets"] = ident["retrieval_assets"]
        if workflow == "qa":
            agent = FixedAgent(
                cfg,
                retriever,
                model,
                ledger,
                store,
                TraceRecorder(TraceStore(out / "traces.sqlite")),
                versions,
            )
        else:
            agent = NumericAgent(model, ledger, store, versions)
        setup_seconds = perf_counter() - total_started
        task_by_id = {q["id"]: q for q in tasks}
        paused = False
        processed_this_invocation = 0
        try:
            for item in schedule:
                prior = ledger.job(item["run_id"])
                if prior and prior["status"] in {"complete", "failed", "blocked"}:
                    continue
                processed_this_invocation += 1
                started = perf_counter()
                job = {**item, "status": "pending", "stage": phase, "backend": backend}
                ledger.save_job(job)
                task = task_by_id[item["question_id"]]
                method = item["method"]
                cell = item["cell"]
                cp = cell["checkpoint"]
                candidate = item["candidate"]
                jid = item["run_id"]
                seed = int(
                    digest(
                        [
                            task["id"],
                            cell,
                            method,
                            item["rep"],
                            candidate if method == "full" else "shared",
                        ]
                    )[:8],
                    16,
                )
                stop = (
                    (BOUNDARY_CURSOR[cp] if workflow == "qa" else agent.checkpoints[cp])
                    if candidate is None
                    else (5 if workflow == "qa" else 4)
                )
                try:
                    if method == "full" or candidate is None:
                        state = agent.initial(task, seed)
                    else:
                        parent = next(
                            s
                            for s in schedule
                            if s["question_id"] == item["question_id"]
                            and s["cell"] == cell
                            and s["method"] == method
                            and s["rep"] == item["rep"]
                            and s["candidate"] is None
                        )
                        saved = ledger.job(parent["run_id"])
                        if not saved or saved["status"] != "complete":
                            job.update(
                                status="blocked",
                                correct=0,
                                reason="Prefix did not reach checkpoint",
                            )
                            ledger.save_job(job)
                            continue
                        if method == "framework":
                            state = agent.restore(saved["reference"], jid, cp)
                        else:
                            t = perf_counter()
                            state = json.loads((out / saved["reference"]).read_text())
                            ledger.event(
                                jid, "ordinary_restore", duration_seconds=perf_counter() - t
                            )
                        state = deepcopy(state)
                        if digest(state) != saved["state_hash"]:
                            raise ValueError("Restored prefix differs")
                    if workflow == "qa":
                        agent.config = cfg.model_copy(
                            update={"arms": {"A": 3, "B": candidate or 8}}
                        )
                        state = agent.advance(
                            state, jid, arm="B" if candidate is not None else "A", stop=stop
                        )
                    else:
                        state = agent.advance(
                            state, jid, digits=candidate if candidate is not None else 8, stop=stop
                        )
                    job.update(status="complete", state_hash=digest(state))
                    if candidate is None:
                        if method == "framework":
                            reference = agent.capture(state, cp, jid)
                        else:
                            t = perf_counter()
                            path = Path("ordinary") / (jid + ".json")
                            (out / path).parent.mkdir(exist_ok=True)
                            (out / path).write_text(json.dumps(state, sort_keys=True))
                            reference = str(path)
                            ledger.event(
                                jid,
                                "ordinary_save",
                                bytes=(out / path).stat().st_size,
                                duration_seconds=perf_counter() - t,
                            )
                        job.update(reference=reference, state=state)
                    else:
                        job.update(
                            raw_answer=state["raw_answer"],
                            correct=score(state["raw_answer"], task["answer"])["correct"]
                            if workflow == "qa"
                            else correct(state["raw_answer"], task["answer"]),
                            executed_steps=state["executed_steps"],
                        )
                except BudgetStop:
                    paused = True
                    job.update(
                        status="paused_budget", reason="Cumulative reservation cap exhausted"
                    )
                except (
                    AmbiguousCall,
                    ModelFailure,
                    ValueError,
                    ArithmeticError,
                    KeyError,
                    TypeError,
                    SyntaxError,
                ) as exc:
                    job.update(status="failed", correct=0, error=type(exc).__name__)
                finally:
                    job["wall_seconds"] = (
                        (prior or {}).get("wall_seconds", 0) + perf_counter() - started
                    )
                    ledger.save_job(job)
                if paused:
                    break
        finally:
            ledger.export(out / "raw")
            if backend == "real":
                model.client.close()
            invocations = ledger.meta("invocations") or []
            invocations.append(
                {
                    "pipeline_wall_seconds": perf_counter() - total_started,
                    "setup_seconds": setup_seconds,
                    "processed_jobs": processed_this_invocation,
                    "status": "paused_budget" if paused else "invocation_exit",
                    "scope": "Includes setup, tasks and first raw export; final report rendering excluded",
                }
            )
            ledger.meta("invocations", invocations)
            ledger.export(out / "raw")
        records = ledger.jobs()
        events = ledger.events()
        calls = ledger.calls()
        by_method = {}
        by_job = {j["run_id"]: j for j in records}
        for method in methods:
            model_calls = [c for c in calls if by_job[c["job"]]["method"] == method]
            mevents = [
                e for e in events if e["job"] in by_job and by_job[e["job"]]["method"] == method
            ]
            by_method[method] = {
                "actual_usage_priced_or_reserved_usd": sum(
                    c["charged_estimate_usd"] for c in model_calls
                ),
                "input_tokens_known_sum": sum(
                    (c.get("usage") or {}).get("input_tokens", 0) for c in model_calls
                ),
                "cached_tokens_known_sum": sum(
                    (c.get("usage") or {}).get("cached_tokens", 0) for c in model_calls
                ),
                "unknown_usage_attempts": sum(c.get("usage") is None for c in model_calls),
                "model_attempts": len(model_calls),
                "save_restore_seconds": sum(
                    e.get("duration_seconds", 0)
                    for e in mevents
                    if e["kind"]
                    in {"snapshot_save", "snapshot_restore", "ordinary_save", "ordinary_restore"}
                ),
                "snapshot_bytes_written": sum(
                    e.get("bytes", 0)
                    for e in mevents
                    if e["kind"] in {"snapshot_save", "ordinary_save"}
                ),
                "cold_campaign_usd": sum(
                    c["charged_estimate_usd"]
                    for c in model_calls
                    if by_job[c["job"]]["cost_scope"] == "cold_campaign"
                ),
                "observed_reuse_increment_usd": sum(
                    c["charged_estimate_usd"]
                    for c in model_calls
                    if by_job[c["job"]]["cost_scope"] == "reuse_increment"
                ),
            }
        report = {
            "backend": backend,
            "workflow": workflow,
            "phase": phase,
            "by_method": by_method,
            "setup_seconds": setup_seconds,
            "wall_seconds_including_setup": invocations[-1]["pipeline_wall_seconds"],
            "wall_seconds_all_invocations": sum(v["pipeline_wall_seconds"] for v in invocations),
            "wall_seconds_active_invocations": sum(
                v["pipeline_wall_seconds"] for v in invocations if v["processed_jobs"] > 0
            ),
            "wall_seconds_dedup_only_invocations": sum(
                v["pipeline_wall_seconds"] for v in invocations if v["processed_jobs"] == 0
            ),
            "invocations": invocations,
            "status": "paused_budget" if paused else "terminal schedule",
            "complete_panel": len(records) == len(schedule)
            and all(j["status"] in {"complete", "failed", "blocked"} for j in records),
            "scheduled_tasks": len(schedule),
            "jobs": len(records),
            "calls": len(calls),
            "model_events_fixture_only": sum(e["kind"] == "model" for e in events)
            if backend == "offline"
            else None,
            "actual_or_reserved_cost_usd": sum(c["charged_estimate_usd"] for c in calls),
            "interpretation": "Fixture verifies execution only, no real accuracy/cost effect; real full-run is not a truth oracle; statistical inference blocked",
            "failed": sum(j["status"] == "failed" for j in records),
            "blocked": sum(j["status"] == "blocked" for j in records),
        }
        (out / "execution-summary.json").write_text(json.dumps(report, indent=2))
        return report
