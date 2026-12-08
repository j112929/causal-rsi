import fcntl
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import yaml

from causal_eval.pilot.config import PilotConfig, digest
from causal_eval.pilot.ledger import AmbiguousCall, BudgetStop, Ledger
from causal_eval.pilot.model import ModelFailure, OfflineModel, OpenAIModel
from causal_eval.pilot.runner import source_identity
from causal_eval.pilot.tokenizer import encoding
from retrieval_diagnostics.baseline import grade
from retrieval_diagnostics.evidence import (
    LexicalDiversityReranker,
    answer_messages,
    input_tokens,
    locator,
    oracle_docs,
    pack,
    public,
    serialize_docs,
    support_audit,
    without_read_notes,
)

CONFIG = Path("configs/retrieval-diagnostics-v1/study.yaml")


def config():
    c = yaml.safe_load(CONFIG.read_text())
    if c["model"] != "gpt-4.1-mini-2025-04-14" or len(c["conditions"]) != 7:
        raise ValueError("Frozen diagnostic design differs")
    return c


def code_identity():
    paths = sorted(Path("scripts/retrieval_diagnostics").glob("*.py")) + [
        Path("scripts/diagnose_retrieval.py")
    ]
    if Path("scripts/diagnose_retrieval_v2.py").exists():
        paths.append(Path("scripts/diagnose_retrieval_v2.py"))
    return {str(p): sha256(p.read_bytes()).hexdigest() for p in paths}


def identity(archive, study=None):
    return {
        "config": study or config(),
        "archive": archive.identity,
        "diagnostic_code": code_identity(),
        "runtime_source_hash": source_identity()["source_hash"],
        "dependencies": source_identity()["dependencies"],
        "schema": (study or config())["version"],
        "paid_authorized": False,
    }


def cases(archive, limit_questions=None, study=None):
    c = study or config()
    ranker = LexicalDiversityReranker()
    corpus = {d["id"]: d for d in archive.retriever.corpus}
    ids = sorted(archive.by_question)
    allowed = set(ids if limit_questions is None else ids[:limit_questions])
    for prefix in archive.prefixes:
        if prefix["task_id"] not in allowed:
            continue
        start = perf_counter()
        state = archive.restore(prefix)
        restore_seconds = perf_counter() - start
        before = digest(state)
        q = archive.by_question[prefix["task_id"]]
        pq = public(q)
        query = state["query_final"]
        rng = np.random.default_rng()
        rng.bit_generator.state = deepcopy(state["rng"])
        seed = int(rng.integers(2**31))
        start = perf_counter()
        candidates = archive.retriever.search(query, 8)
        retrieval_seconds = perf_counter() - start
        start = perf_counter()
        reranked = ranker.rank(pq, query, candidates, 3)
        rerank_seconds = perf_counter() - start
        # Validate immutable archived retrieval/answer semantics on the same shared prefix.
        historical = {
            r["arm"]: r
            for r in archive.runs
            if r["stage"] == "main"
            and r["method"] == "after_read"
            and r["task_id"] == q["id"]
            and r["prefix_id"] == prefix["prefix_id"]
        }
        for arm, k in [("A", 3), ("B", 8)]:
            expected = historical[arm]["answer_state"]["evidence_final"]
            if candidates[:k] != expected:
                raise ValueError("Retrieval replay differs from archived candidates")
        oracle = oracle_docs(locator(q), q["context"])
        for condition in sorted(
            c["conditions"],
            key=lambda name: digest([c["seed"], q["id"], prefix["prefix_id"], name]),
        ):
            history = deepcopy(state["messages"])
            packing = None
            if condition == "oracle_no_notes":
                history = without_read_notes(history)
            if condition == "oracle_clean":
                history = [deepcopy(history[0]), {"role": "user", "content": pq.question}]
            if condition.startswith("oracle_"):
                docs = deepcopy(oracle)
            elif condition.endswith("rerank3"):
                docs = deepcopy(reranked)
            else:
                docs = deepcopy(candidates[: 3 if condition.endswith("top3") else 8])
            unmodified_docs = deepcopy(docs)
            packing_seconds = 0.0
            if condition.startswith("budget_"):
                pack_started = perf_counter()
                docs, packing = pack(
                    history,
                    docs,
                    c["max_input_tokens"],
                    c["final_evidence_tokens"],
                    c["document_tokens"],
                )
                packing_seconds = perf_counter() - pack_started
            messages = answer_messages(history, docs)
            estimated = input_tokens(messages)
            if condition.startswith("original_"):
                old = historical["A" if condition.endswith("top3") else "B"]
                call = next(
                    x
                    for x in archive.by_call[old["run_id"]]
                    if x["stage"] == "answer" and x["status"] == "complete"
                )
                if messages != call["messages"] or seed != call["seed"]:
                    raise ValueError("Original request/seed replay mismatch")
            final = support_audit(q, docs, corpus)
            hist = support_audit(
                q, ([] if condition == "oracle_clean" else state["evidence_first"]) + docs, corpus
            )
            key = {
                "question_id": pq.id,
                "prefix_id": prefix["prefix_id"],
                "condition": condition,
                "version": c["version"],
            }
            case = {
                **key,
                "run_id": digest([key, archive.identity, c]),
                "prefix_hash": before,
                "snapshot_hash": prefix["snapshots"]["after_read"],
                "query_final": query,
                "seed": seed,
                "messages": messages,
                "request_content_hash": digest(messages),
                "input_token_estimate": estimated,
                "final_evidence_token_estimate": len(
                    encoding().encode(serialize_docs(docs), disallowed_special=())
                ),
                "document_count": len(docs),
                "blocked": estimated > c["max_input_tokens"],
                "documents": docs,
                "packing": packing,
                "packing_seconds": packing_seconds,
                "prepack_support": support_audit(q, unmodified_docs, corpus),
                "final_support": final,
                "history_support": hist,
                "retrieval_seconds": retrieval_seconds / 5
                if not condition.startswith("oracle_")
                else 0,
                "rerank_seconds": rerank_seconds if condition.endswith("rerank3") else 0,
                "timing_scope": "Measured during plan preparation: retrieval allocated over 5 non-oracle branches; restore allocated over all configured conditions. Not answer-time provider/tool execution.",
                "restore_seconds": restore_seconds / len(c["conditions"]),
                "evaluation_gold": q["answer"],
                "identity": archive.identity,
            }
            if digest(state) != before:
                raise ValueError("Branch mutated shared prefix")
            yield case


def prepare(archive, out):
    started = perf_counter()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ident = identity(archive)
    manifest = out / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != ident:
        raise ValueError("Plan identity changed; use new output")
    if manifest.exists() and (out / "cases.jsonl").exists() and (out / "budget.json").exists():
        return json.loads((out / "budget.json").read_text())
    rows = list(cases(archive))
    assert len(rows) == 1050
    manifest.write_text(json.dumps(ident, indent=2))
    (out / "cases.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    )
    cfg = PilotConfig()
    groups = {}
    for name in config()["conditions"]:
        group = [r for r in rows if r["condition"] == name]
        inp = sum(r["input_token_estimate"] for r in group)
        # Usage estimates use conservative local framing and max answer output, no cache discount.
        groups[name] = {
            "calls_without_retries": len(group),
            "local_input_tokens_estimate": inp,
            "output_tokens_cap": len(group) * 128,
            "no_cache_usage_projection_usd": (inp * 0.4 + len(group) * 128 * 1.6) / 1e6,
            "input_tokens_mean": inp / len(group),
            "blocked_before_call": sum(r["blocked"] for r in group),
        }
    bound = len(rows) * cfg.max_attempts * ((cfg.max_input_tokens + 512) * 0.4 + 128 * 1.6) / 1e6
    result = {
        "status": "NEW REAL CALLS NOT AUTHORIZED / NOT RUN",
        "calls_without_retries": len(rows),
        "preparation_operations": {
            "snapshot_restores": 150,
            "shared_top8_retrievals": 150,
            "reranks": 150,
            "oracle_constructions": 150,
            "budget_packs": 450,
        },
        "preparation_seconds": perf_counter() - started,
        "preparation_timing_scope": "prepare function only, excludes initial archive load and separate baseline reconstruction",
        "max_http_attempts": len(rows) * cfg.max_attempts,
        "groups": groups,
        "local_input_tokens_estimate": sum(r["input_token_estimate"] for r in rows),
        "output_token_cap_no_retry": 128 * len(rows),
        "no_cache_usage_projection_usd": sum(
            g["no_cache_usage_projection_usd"] for g in groups.values()
        ),
        "all_attempt_reservation_bound_usd": bound,
        "prices": cfg.prices_per_million,
        "price_source": cfg.price_source,
        "price_status": "Configured rate from prior pilot, estimate not invoice; verify rates before new paid approval",
        "reuse": "150 historical prefixes are sunk cost, zero new plan/read calls. New intervention study cost is incremental answer-only; not a fresh full-agent cost comparison. Historical prefix generation cost $0.0730816 remains in old study, not erased or re-billed.",
        "provider_cache": "Actual cached usage reported; no cache-disabled claim",
        "runtime": "Estimate from historical mean answer latency ×1050, serial; local plan timings are measured separately, not new model time",
        "optional_smoke": {
            "additional_answer_calls": 42,
            "note": "A separately executed 2-question smoke adds 42 calls; full 50-question run still includes those two questions. Include this increment if authorizing both.",
        },
        "latency_seconds_projection": float(
            np.mean([r["duration_seconds"] for r in archive.calls if r["stage"] == "answer"])
        )
        * len(rows),
    }
    smoke_ids = set(sorted({r["question_id"] for r in rows})[:2])
    smoke = [r for r in rows if r["question_id"] in smoke_ids]
    smoke_input = sum(r["input_token_estimate"] for r in smoke)
    smoke_projection = (smoke_input * 0.4 + len(smoke) * 128 * 1.6) / 1e6
    smoke_bound = (
        len(smoke) * cfg.max_attempts * ((cfg.max_input_tokens + 512) * 0.4 + 128 * 1.6) / 1e6
    )
    result["optional_smoke"].update(
        local_input_tokens_estimate=smoke_input,
        no_cache_usage_projection_usd=smoke_projection,
        all_attempt_reservation_bound_usd=smoke_bound,
    )
    result["full_plus_optional_smoke"] = {
        "calls_without_retries": len(rows) + len(smoke),
        "no_cache_usage_projection_usd": result["no_cache_usage_projection_usd"] + smoke_projection,
        "all_attempt_reservation_bound_usd": bound + smoke_bound,
    }
    (out / "budget.json").write_text(json.dumps(result, indent=2))
    return result


def run(
    archive,
    plan,
    out,
    backend="offline",
    approve=False,
    budget=None,
    validation=None,
    limit_questions=None,
    study=None,
    phase="all",
):
    plan, out = Path(plan), Path(out)
    if limit_questions is not None and not 1 <= limit_questions <= 50:
        raise ValueError("Question limit must be 1..50")
    expected = identity(archive, study)
    c = expected["config"]
    if json.loads((plan / "manifest.json").read_text()) != expected:
        raise ValueError("Stale plan; preserve prior records and use a new version/output")
    raw = (plan / "cases.jsonl").read_bytes()
    plan_hash = sha256(raw).hexdigest()
    if backend == "real":
        if not approve or budget is None or budget <= 0:
            raise PermissionError("New explicit paid approval and budget required")
        proof = json.loads(Path(validation).read_text()) if validation else {}
        if (
            proof.get("identity") != expected
            or not proof.get("passed")
            or proof.get("plan_sha256") != plan_hash
        ):
            raise PermissionError("Current offline validation proof required")
    if budget is not None and budget < 0:
        raise ValueError("Budget cannot be negative")
    cap = 1 if budget is None else budget
    cfg = PilotConfig(version=c["version"], budget_usd=max(cap, 0.000001))
    phase_conditions = c["conditions"] if phase == "all" else c.get("phases", {})[phase]
    selected = [json.loads(line) for line in raw.splitlines()]
    ids = sorted({r["question_id"] for r in selected})
    allowed = set(ids if limit_questions is None else ids[:limit_questions])
    selected = [
        r for r in selected if r["condition"] in phase_conditions and r["question_id"] in allowed
    ]
    schedule = [
        {k: r[k] for k in ["run_id", "question_id", "prefix_id", "condition"]} for r in selected
    ]
    manifest = {
        **expected,
        "backend": backend,
        "plan_sha256": plan_hash,
        "question_limit": limit_questions,
        "phase": phase,
        "phase_conditions": phase_conditions,
        "schedule": schedule,
        "budget_policy": "Authorized cap recorded in budget_history; not part of request identity",
    }
    out.mkdir(parents=True, exist_ok=True)
    with (out / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ledger = Ledger(out / "diagnostic.sqlite", manifest, cap)
        history = ledger.meta("budget_history") or []
        if not history or history[-1]["cap_usd"] != cap:
            history.append({"cap_usd": cap, "backend": backend, "new_paid_flag": approve})
            ledger.meta("budget_history", history)
        model = OpenAIModel(cfg, True) if backend == "real" else OfflineModel()
        paused = False
        try:
            for case in selected:
                prior = ledger.job(case["run_id"])
                if prior and prior["status"] in {"complete", "failed", "blocked"}:
                    continue
                began = perf_counter()
                if prior:
                    ledger.event(
                        case["run_id"],
                        "diagnostic_resume",
                        prior_status=prior["status"],
                        cap_usd=cap,
                    )
                names = [
                    "run_id",
                    "question_id",
                    "prefix_id",
                    "condition",
                    "prefix_hash",
                    "snapshot_hash",
                    "query_final",
                    "seed",
                    "request_content_hash",
                    "input_token_estimate",
                    "final_evidence_token_estimate",
                    "document_count",
                    "packing",
                    "packing_seconds",
                    "prepack_support",
                    "final_support",
                    "history_support",
                    "identity",
                    "retrieval_seconds",
                    "rerank_seconds",
                    "restore_seconds",
                    "timing_scope",
                ]
                job = {k: case[k] for k in names if k in case}
                job.update(
                    stage="diagnostic",
                    backend=backend,
                    status="pending",
                    answer_model=model.name,
                    resume_count=(prior or {}).get("resume_count", 0) + int(prior is not None),
                    pause_count=(prior or {}).get("pause_count", 0),
                )
                ledger.save_job(job)
                try:
                    if case["blocked"]:
                        job.update(
                            status="blocked",
                            error="prospective_input_limit",
                            grading=grade("", case["evaluation_gold"]),
                        )
                    else:
                        answer = model.complete(
                            deepcopy(case["messages"]),
                            "answer",
                            case["seed"],
                            case["run_id"],
                            ledger,
                        )
                        job.update(
                            status="complete", grading=grade(answer, case["evaluation_gold"])
                        )
                except BudgetStop:
                    paused = True
                    job.update(
                        status="paused_budget",
                        pause_reason="Authorized estimate/reservation cap exhausted before next request",
                        pause_count=job["pause_count"] + 1,
                    )
                except AmbiguousCall:
                    job.update(
                        status="failed",
                        error="ambiguous_prior_call_no_automatic_reissue",
                        grading=grade("", case["evaluation_gold"]),
                    )
                except (ModelFailure, ValueError, RuntimeError) as exc:
                    job.update(
                        status="failed",
                        error=type(exc).__name__,
                        grading=grade("", case["evaluation_gold"]),
                    )
                finally:
                    elapsed = perf_counter() - began
                    known_prior = (prior or {}).get(
                        "wall_seconds_known", (prior or {}).get("wall_seconds")
                    )
                    missing_prior = bool(prior) and (
                        (prior.get("wall_seconds") is None)
                        or prior.get("wall_seconds_missing_prior", False)
                    )
                    job.update(
                        wall_seconds_known=(known_prior or 0) + elapsed,
                        wall_seconds=None if missing_prior else (known_prior or 0) + elapsed,
                        wall_seconds_missing_prior=missing_prior,
                        last_attempt_seconds=elapsed,
                    )
                    ledger.save_job(job)
                if paused:
                    ledger.event(
                        case["run_id"],
                        "budget_pause",
                        reason=job["pause_reason"],
                        wall_seconds=job["wall_seconds"],
                        wall_seconds_known=job["wall_seconds_known"],
                        cap_usd=cap,
                    )
                    break
        finally:
            ledger.export(out / "raw")
            if backend == "real":
                model.client.close()
        return {
            "jobs": len(ledger.jobs()),
            "calls": len(ledger.calls()),
            "backend": backend,
            "status": "paused_budget" if paused else "finished_selected_schedule",
        }


def analyze(raw, out):
    from retrieval_diagnostics.analysis import analyze as analyze_records

    return analyze_records(raw, out)
