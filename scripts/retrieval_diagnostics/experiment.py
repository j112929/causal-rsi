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
from retrieval_diagnostics.baseline import grade, labels, summarize
from retrieval_diagnostics.evidence import (
    LexicalDiversityReranker,
    answer_messages,
    input_tokens,
    locator,
    oracle_docs,
    pack,
    public,
    support_audit,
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
    return {str(p): sha256(p.read_bytes()).hexdigest() for p in paths}


def identity(archive):
    return {
        "config": config(),
        "archive": archive.identity,
        "diagnostic_code": code_identity(),
        "runtime_source_hash": source_identity()["source_hash"],
        "dependencies": source_identity()["dependencies"],
        "schema": "retrieval-diagnostics-v1",
        "paid_authorized": False,
    }


def cases(archive, limit_questions=None):
    c = config()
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
                "timing_scope": "Measured during plan preparation: retrieval allocated equally over 5 non-oracle branches; snapshot restore equally over 7 branches. Not new provider/tool execution during answer-only run.",
                "restore_seconds": restore_seconds / 7,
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
):
    plan = Path(plan)
    out = Path(out)
    if limit_questions is not None and not 1 <= limit_questions <= 50:
        raise ValueError("Question limit must be 1..50")
    expected = identity(archive)
    if json.loads((plan / "manifest.json").read_text()) != expected:
        raise ValueError("Stale plan")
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
    cfg = PilotConfig(version="retrieval-diagnostics-v1", budget_usd=budget or 1)
    manifest = {
        **expected,
        "backend": backend,
        "budget_usd": budget,
        "plan_sha256": plan_hash,
        "question_limit": limit_questions,
    }
    out.mkdir(parents=True, exist_ok=True)
    with (out / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ledger = Ledger(out / "diagnostic.sqlite", manifest, budget or 1)
        model = OpenAIModel(cfg, True) if backend == "real" else OfflineModel()
        selected = [json.loads(line) for line in raw.splitlines()]
        ids = sorted({r["question_id"] for r in selected})
        if limit_questions is not None:
            selected = [r for r in selected if r["question_id"] in set(ids[:limit_questions])]
        try:
            for case in selected:
                prior = ledger.job(case["run_id"])
                if prior and prior["status"] in {"complete", "failed", "blocked"}:
                    continue
                began = perf_counter()
                job = {
                    k: case[k]
                    for k in [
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
                }
                job.update(
                    stage="diagnostic", backend=backend, status="pending", answer_model=model.name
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
                        # The model receives only messages, never case/evaluation/gold objects.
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
                    raise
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
                job["wall_seconds"] = perf_counter() - began
                ledger.save_job(job)
        finally:
            ledger.export(out / "raw")
            if backend == "real":
                model.client.close()
        return {"jobs": len(ledger.jobs()), "calls": len(ledger.calls()), "backend": backend}


def analyze(raw, out):
    raw = Path(raw)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((raw / "manifest.json").read_text())
    jobs = [json.loads(x) for x in (raw / "runs.jsonl").read_text().splitlines()]
    calls = [json.loads(x) for x in (raw / "calls.jsonl").read_text().splitlines()]
    rows = []
    for j in jobs:
        g = j.get("grading", grade("", ""))
        f = j["final_support"]
        h = j["history_support"]
        rows.append(
            {
                **j,
                "correct": g["correct"],
                "unknown": g["unknown"],
                "format_error": not g["format_valid"],
                "strict_format_error": not g["strict_format_valid"],
                "final_document_recall": f["document_recall"],
                "final_sentence_recall": f["sentence_recall"],
                "history_sentence_recall": h["sentence_recall"],
                "final_all_sentences": f["all_sentences"],
                "history_all_sentences": h["all_sentences"],
                "labels": labels(g, f, h, j["status"]),
            }
        )
    groups = {
        c: summarize([r for r in rows if r["condition"] == c]) for c in config()["conditions"]
    }
    for condition, g in groups.items():
        ids = {r["run_id"] for r in rows if r["condition"] == condition}
        cs = [c for c in calls if c["job"] in ids]
        g["usage_cost"] = {
            "input_tokens": sum((c.get("usage") or {}).get("input_tokens", 0) for c in cs),
            "output_tokens": sum((c.get("usage") or {}).get("output_tokens", 0) for c in cs),
            "cached_tokens": sum((c.get("usage") or {}).get("cached_tokens", 0) for c in cs),
            "charged_estimate_usd": sum(c["charged_estimate_usd"] for c in cs),
            "http_attempts": len(cs),
            "retries": sum(c.get("attempt", 1) > 1 for c in cs),
            "unknown_usage_attempts": sum(c.get("usage") is None for c in cs),
            "model_seconds": sum(c.get("duration_seconds", 0) for c in cs),
        }
        g["local_latency"] = {
            name: sum(r[name] for r in rows if r["condition"] == condition)
            for name in [
                "retrieval_seconds",
                "rerank_seconds",
                "restore_seconds",
                "packing_seconds",
                "wall_seconds",
            ]
        }
    expected_questions = manifest.get("question_limit") or 50
    complete = len(jobs) == expected_questions * 3 * 7 and all(
        j["status"] in {"complete", "failed", "blocked"} for j in jobs
    )
    result = {
        "backend": manifest["backend"],
        "status": "REAL EXPLORATORY"
        if manifest["backend"] == "real"
        else "OFFLINE FIXTURE; not model-performance evidence",
        "complete_panel": complete,
        "groups": groups,
        "contrasts": {},
        "inference": "Point estimates only. Existing confirmatory statistical gates not qualified for these outcomes/comparisons. No confirmatory CI or equivalence.",
        "manifest": manifest,
    }
    if not complete:
        result["status"] = "INCOMPLETE; answer accuracy and contrasts unavailable"
        for group in groups.values():
            group["question_macro"]["correct"] = None
    if complete:
        for b, a in [
            ("budget_rerank3", "budget_top3"),
            ("oracle_clean", "oracle_history"),
            ("original_top8", "original_top3"),
        ]:
            result["contrasts"][b + " - " + a] = (
                groups[b]["question_macro"]["correct"] - groups[a]["question_macro"]["correct"]
            )
    (out / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result
