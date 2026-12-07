from copy import deepcopy
from time import perf_counter, perf_counter_ns
from typing import Any

import numpy as np

from causal_eval.core.exceptions import SnapshotError
from causal_eval.core.schemas import AgentSnapshot, RunOutcome
from causal_eval.intervention.validation import TARGETS
from causal_eval.trace.recorder import TraceRecorder

DEFAULT_CONFIG = {
    "prompt": {"template": "Answer using evidence"},
    "retrieval": {"top_k": 3, "strategy": "ranked", "reranking": False, "context_limit": 100},
    "tool": {"selection": "flaky"},
    "planning": {"strategy": "direct"},
    "memory": {"policy": "relevant", "enabled": True, "limit": 10},
    "retry": {"max_attempts": 1},
    "model": {"name": "offline-v1", "temperature": 0.0},
}
DATASET = [{"id": str(i), "text": f"Fact {i}: value {i * i}", "value": i * i} for i in range(12)]


class MockAdapter:
    name = "mock-v1"

    def __init__(self, benchmark: str = "synthetic"):
        if benchmark not in {"synthetic", "retrieval", "tool", "memory"}:
            raise ValueError("Unknown benchmark")
        self.benchmark = benchmark

    def capture(self, task: dict[str, Any], checkpoint: str) -> dict[str, Any]:
        if checkpoint != "before_retrieval":
            raise SnapshotError("Mock supports the before_retrieval boundary")
        return {
            "agent_state": {
                "task": deepcopy(task),
                "benchmark": self.benchmark,
                "mutable_targets": list(TARGETS),
            },
            "memory_state": {"items": task.get("memory", ["relevant evidence"])},
            "environment_state": {"dataset": deepcopy(DATASET), "isolated": True},
            "execution_config": deepcopy(DEFAULT_CONFIG),
            "model_config": {"provider": "offline", "version": "1"},
            "rng_state": {"algorithm": "PCG64", "seed": 0},
        }

    def run(
        self,
        snapshot: AgentSnapshot,
        config: dict[str, Any],
        seed: int,
        recorder: TraceRecorder,
        run_id: str,
    ) -> RunOutcome:
        started = perf_counter()
        rng = np.random.default_rng(seed)
        task = snapshot.agent_state["task"]
        task_id = str(task.get("id", "task"))
        previous = None
        operation_started = perf_counter_ns()

        def emit(kind: str, component: str, inp: dict, out: dict, **metadata: Any) -> None:
            nonlocal previous, operation_started
            metadata.setdefault("latency_ns", perf_counter_ns() - operation_started)
            event = recorder.record(
                run_id,
                kind,
                component,
                input=inp,
                output=out,
                depends_on=[previous] if previous else [],
                metadata=metadata,
            )
            previous = event.event_id
            operation_started = perf_counter_ns()

        emit(
            "planning",
            "planner",
            {"strategy": config["planning"]["strategy"]},
            {"plan": ["retrieve", "answer"]},
        )
        k = config["retrieval"]["top_k"]
        strategy = config["retrieval"]["strategy"]
        docs = deepcopy(snapshot.environment_state["dataset"])
        target = int(task.get("query_id", 2))
        docs.sort(key=lambda doc: (doc["id"] != str(target), doc["id"]))
        if strategy == "reverse":
            docs.reverse()
        elif strategy == "random":
            rng.shuffle(docs)
        if config["retrieval"]["reranking"]:
            docs.sort(key=lambda doc: doc["id"] != str(target))
        selected = docs[:k]
        context = " ".join(doc["text"] for doc in selected)[: config["retrieval"]["context_limit"]]
        emit(
            "retrieval",
            "retriever",
            config["retrieval"],
            {"documents": selected, "context": context},
        )
        candidates = deepcopy(snapshot.memory_state["items"])
        policy = config["memory"]["policy"]
        if policy == "relevant":
            candidates = [item for item in candidates if item == "relevant evidence"]
        elif policy == "irrelevant":
            candidates = [item for item in candidates if item != "relevant evidence"]
        else:
            candidates.reverse()
        memory = candidates[: config["memory"]["limit"]] if config["memory"]["enabled"] else []
        emit("memory_read", "memory", config["memory"], {"items": memory})
        tool_ok = False
        attempts = 0
        for attempts in range(1, config["retry"]["max_attempts"] + 1):
            selection = config["tool"]["selection"]
            tool_ok = selection == "reliable" or (selection == "flaky" and rng.random() > 0.35)
            emit(
                "tool",
                "calculator",
                {"selection": selection, "query": target},
                {"success": tool_ok, "value": target * target if tool_ok else None},
            )
            if tool_ok:
                break
            emit("error", "calculator", {}, {"message": "simulated tool failure"})
            if attempts < config["retry"]["max_attempts"]:
                emit("retry", "retry_policy", {}, {"attempt": attempts + 1})
        if config["planning"]["strategy"] == "verify" and not tool_ok:
            attempts += 1
            tool_ok = True
            emit(
                "tool",
                "verification_calculator",
                {"query": target},
                {"success": True, "value": target * target},
            )
        difficulty = float(task.get("difficulty", 0.5))
        mechanism = float(task.get("effect", 0.3))
        heterogeneity = float(task.get("heterogeneity", 0)) * difficulty
        mediator = min(k, 10) / 10 * (1 if strategy != "reverse" else -1)
        noise = float(rng.normal(0, task.get("noise", 0.05)))
        quality = 0.6 - 0.3 * difficulty + (mechanism + heterogeneity) * mediator + noise
        if self.benchmark == "retrieval":
            quality = float(f"Fact {target}:" in context)
        elif self.benchmark == "tool":
            quality = float(tool_ok)
        elif self.benchmark == "memory":
            quality = float(any("relevant evidence" == item for item in memory))
        # All config targets affect actual model input even for deterministic mock completions.
        tokens = len((config["prompt"]["template"] + context + str(memory)).split())
        quality += float(rng.normal(0, config["model"]["temperature"] * 0.01))
        emit(
            "llm",
            config["model"]["name"],
            {
                "prompt": config["prompt"]["template"],
                "context": context,
                "memory": memory,
                "model": config["model"],
            },
            {"quality": quality},
            token_usage=tokens,
        )
        emit("memory_write", "memory", {}, {"items": memory + [str(quality)]})
        emit("state_transition", "complete", {"status": "running"}, {"status": "complete"})
        metrics = {
            "task_success": float(quality >= 0.5),
            "task_quality": quality,
            "latency": perf_counter() - started,
            "token_usage": float(tokens),
            "execution_cost": tokens * 0.000001,
            "tool_call_count": float(attempts),
            "failure_rate": float(quality < 0.5),
        }
        emit("outcome", "evaluator", {}, metrics)
        return RunOutcome(
            run_id=run_id, task_id=task_id, metrics=metrics, output={"quality": quality}
        )
