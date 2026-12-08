import json
from collections.abc import Callable
from copy import deepcopy
from time import perf_counter
from typing import Any

import numpy as np

from causal_eval.core.schemas import AgentSnapshot
from causal_eval.pilot.config import CHECKPOINTS, PROMPTS, STEPS, SYSTEM, PilotConfig, digest
from causal_eval.pilot.ledger import Ledger
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.recorder import TraceRecorder

BOUNDARY_CURSOR = dict(zip(CHECKPOINTS, [1, 2, 3], strict=True))


class FixedAgent:
    def __init__(
        self,
        config: PilotConfig,
        retriever: Any,
        model: Any,
        ledger: Ledger,
        snapshots: SnapshotStore,
        recorder: TraceRecorder,
        versions: dict,
    ):
        self.config, self.retriever, self.model = config, retriever, model
        self.ledger, self.snapshots, self.recorder, self.versions = (
            ledger,
            snapshots,
            recorder,
            versions,
        )

    def initial(self, task: dict, seed: int) -> dict:
        return {
            "task": {"id": task["id"], "question": task["question"]},
            "cursor": 0,
            "pending_steps": list(STEPS),
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": task["question"]},
            ],
            "evidence_first": [],
            "evidence_final": [],
            "plan": None,
            "notes": None,
            "query_first": None,
            "query_final": None,
            "raw_answer": None,
            "rng": np.random.default_rng(seed).bit_generator.state,
            "executed_steps": [],
            "schema": "fixed-agent-v1",
        }

    def trace(
        self, job_id: str, kind: str, component: str, inp: dict, out: dict, **meta: Any
    ) -> None:
        prior = self.recorder.store.events(job_id)
        self.recorder.record(
            job_id,
            kind,
            component,
            input=inp,
            output=out,
            depends_on=[prior[-1].event_id] if prior else [],
            metadata=meta,
        )

    def advance(
        self,
        state: dict,
        job_id: str,
        arm: str = "A",
        stop: int = 5,
        boundary: Callable | None = None,
    ) -> dict:
        state = deepcopy(state)
        if arm not in self.config.arms or state["pending_steps"] != list(STEPS[state["cursor"] :]):
            raise ValueError("Invalid branch or execution cursor")
        while state["cursor"] < stop:
            step = STEPS[state["cursor"]]
            begin = perf_counter()
            if step in {"plan", "read", "answer"}:
                prompt = PROMPTS[step]
                if step == "read":
                    prompt += "\nEvidence: " + json.dumps(
                        state["evidence_first"], ensure_ascii=False, sort_keys=True
                    )
                elif step == "answer":
                    prompt += "\nFinal evidence: " + json.dumps(
                        state["evidence_final"], ensure_ascii=False, sort_keys=True
                    )
                messages = state["messages"] + [{"role": "user", "content": prompt}]
                rng = np.random.default_rng()
                rng.bit_generator.state = deepcopy(state["rng"])
                seed = int(rng.integers(2**31))
                raw = self.model.complete(messages, step, seed, job_id, self.ledger)
                self.trace(
                    job_id,
                    "llm",
                    step,
                    {"messages": messages, "seed": seed},
                    {"raw": raw},
                    model=self.model.name,
                    duration_seconds=perf_counter() - begin,
                )
                state["rng"] = rng.bit_generator.state
                state["messages"] = messages + [{"role": "assistant", "content": raw}]
                if step == "answer":
                    state["raw_answer"] = raw
                else:
                    parsed = json.loads(raw)
                    required = ["plan", "query"] if step == "plan" else ["notes", "query"]
                    if any(
                        not isinstance(parsed.get(key), str) or not parsed[key].strip()
                        for key in required
                    ):
                        raise ValueError("Model returned invalid plan/read JSON")
                    state["plan" if step == "plan" else "notes"] = parsed[required[0]]
                    state["query_first" if step == "plan" else "query_final"] = parsed["query"]
            else:
                final = step == "retrieval_final"
                query = state["query_final" if final else "query_first"]
                k = self.config.arms[arm] if final else self.config.first_top_k
                docs = self.retriever.search(query, k)
                state["evidence_final" if final else "evidence_first"] = docs
                payload = {
                    "step": step,
                    "query": query,
                    "top_k": k,
                    "documents": docs,
                    "duration_seconds": perf_counter() - begin,
                }
                self.ledger.event(job_id, "retrieval", **payload)
                self.trace(
                    job_id,
                    "retrieval",
                    step,
                    {"query": query, "top_k": k},
                    {"documents": docs},
                    duration_seconds=payload["duration_seconds"],
                )
            state["cursor"] += 1
            state["pending_steps"] = list(STEPS[state["cursor"] :])
            state["executed_steps"].append(step)
            self.ledger.event(
                job_id,
                "step",
                step=step,
                cursor=state["cursor"],
                duration_seconds=perf_counter() - begin,
                state_hash=digest(state),
            )
            if boundary:
                for name, cursor in BOUNDARY_CURSOR.items():
                    if cursor == state["cursor"]:
                        boundary(name, deepcopy(state))
        return state

    def capture(self, state: dict, checkpoint: str, job_id: str) -> str:
        if state["cursor"] != BOUNDARY_CURSOR[checkpoint]:
            raise ValueError("Snapshot boundary mismatch")
        started = perf_counter()
        snapshot = self.snapshots.put(
            AgentSnapshot(
                run_id=job_id,
                checkpoint_id=checkpoint,
                agent_state=deepcopy(state),
                memory_state={},
                environment_state={
                    "versions": self.versions,
                    "local_corpus_immutable": True,
                    "remote_model_rng_accessible": False,
                },
                execution_config={"retrieval": {"final_top_k": 3}, "workflow": list(STEPS)},
                model_config={"model": self.model.name, "parameters": self.config.identity()},
                rng_state=deepcopy(state["rng"]),
                limitations=["Remote model RNG/state cannot be snapshotted"],
            )
        )
        size = (self.snapshots.path / f"{snapshot.content_hash}.json").stat().st_size
        self.ledger.event(
            job_id,
            "snapshot_save",
            checkpoint=checkpoint,
            hash=snapshot.content_hash,
            bytes=size,
            duration_seconds=perf_counter() - started,
        )
        return snapshot.content_hash

    def restore(self, reference: str, job_id: str, checkpoint: str) -> dict:
        started = perf_counter()
        self.ledger.event(job_id, "snapshot_restore_attempt", checkpoint=checkpoint, hash=reference)
        try:
            snapshot = self.snapshots.get(reference)
            if snapshot.environment_state["versions"] != self.versions:
                raise ValueError("Snapshot version/provenance mismatch")
            state = deepcopy(snapshot.agent_state)
            if (
                snapshot.checkpoint_id != checkpoint
                or state["cursor"] != BOUNDARY_CURSOR[checkpoint]
            ):
                raise ValueError("Wrong execution boundary")
            if state["rng"] != snapshot.rng_state or state["pending_steps"] != list(
                STEPS[state["cursor"] :]
            ):
                raise ValueError("Incomplete local RNG or pending state")
        except Exception as exc:
            self.ledger.event(
                job_id,
                "snapshot_restore_failure",
                checkpoint=checkpoint,
                hash=reference,
                error=type(exc).__name__,
                duration_seconds=perf_counter() - started,
            )
            raise
        self.ledger.event(
            job_id,
            "snapshot_restore",
            checkpoint=checkpoint,
            hash=reference,
            bytes=(self.snapshots.path / f"{reference}.json").stat().st_size,
            duration_seconds=perf_counter() - started,
            state_hash=digest(state),
        )
        return state
