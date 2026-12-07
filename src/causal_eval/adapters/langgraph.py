from collections.abc import Callable
from copy import deepcopy
from time import perf_counter, perf_counter_ns
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from causal_eval.core.exceptions import SnapshotError
from causal_eval.core.schemas import AgentSnapshot, RunOutcome, new_id
from causal_eval.snapshot.serializer import StateSerializer
from causal_eval.trace.recorder import TraceRecorder


class LangGraphAdapter:
    """Portable adapter for JSON-state graphs built by a user-supplied factory.

    Factory signature: (fresh_checkpointer, recorder, run_id, seed) -> compiled graph.
    Graph nodes read branch config from configurable['causal_config'].
    Graph must interrupt_before the named boundary and emit outcome metrics in state.
    Network/side-effect isolation is an explicit factory contract, not an OS sandbox.
    """

    name = "langgraph-v1"

    def __init__(
        self,
        graph_factory: Callable,
        initial_state: Callable,
        config: dict,
        mutable_targets: list[str],
        isolated: bool = False,
        environment: dict | None = None,
    ):
        self.graph_factory, self.initial_state = graph_factory, initial_state
        self.config, self.mutable_targets = deepcopy(config), mutable_targets
        self.isolated, self.environment = isolated, environment or {}

    def capture(self, task: dict, checkpoint: str) -> dict:
        saver = InMemorySaver()
        graph = self.graph_factory(saver, None, new_id(), 0)
        run_config: Any = {
            "configurable": {"thread_id": new_id(), "causal_config": deepcopy(self.config)}
        }
        graph.invoke(self.initial_state(deepcopy(task)), run_config)
        state = graph.get_state(run_config)
        if checkpoint not in state.next or state.interrupts:
            raise SnapshotError("Graph must pause at the named static interrupt_before boundary")
        saved = saver.get_tuple(run_config)
        if saved is None or saved.pending_writes:
            raise SnapshotError("Only quiescent checkpoints without pending writes are portable")
        data = {"checkpoint": saved.checkpoint, "metadata": saved.metadata}
        StateSerializer.dumps(data)
        return {
            "agent_state": {
                "task": deepcopy(task),
                "langgraph": data,
                "mutable_targets": self.mutable_targets,
            },
            "execution_config": deepcopy(self.config),
            "environment_state": {**deepcopy(self.environment), "isolated": self.isolated},
            "model_config": {"provider": "factory-defined"},
            "rng_state": {"seed": 0},
            "limitations": [
                "Portable LangGraph checkpoints require strict JSON state, no pending writes or subgraphs",
                "Graph factory is responsible for dependency isolation and model version provenance",
            ],
        }

    def run(
        self, snapshot: AgentSnapshot, config: dict, seed: int, recorder: TraceRecorder, run_id: str
    ) -> RunOutcome:
        started = perf_counter()
        saver = InMemorySaver()
        graph = self.graph_factory(saver, recorder, run_id, seed)
        data = deepcopy(snapshot.agent_state["langgraph"])
        run_config: Any = {
            "configurable": {
                "thread_id": new_id(),
                "checkpoint_ns": "",
                "causal_config": deepcopy(config),
            }
        }
        restored_config = saver.put(
            run_config, data["checkpoint"], data["metadata"], data["checkpoint"]["channel_versions"]
        )
        restored_config["configurable"]["causal_config"] = deepcopy(config)
        state = graph.get_state(restored_config)
        if snapshot.checkpoint_id not in state.next:
            raise SnapshotError("Restored graph boundary differs from snapshot")
        output = graph.invoke(None, restored_config)
        metrics = dict(output["metrics"])
        metrics["latency"] = perf_counter() - started
        recorder.record(run_id, "outcome", "langgraph_evaluator", output=metrics)
        return RunOutcome(
            run_id=run_id,
            task_id=str(snapshot.agent_state["task"].get("id", "task")),
            metrics=metrics,
            output={"answer": output.get("answer")},
        )


class RagState(TypedDict, total=False):
    task: dict
    context: str
    answer: str
    metrics: dict


def offline_rag_adapter() -> LangGraphAdapter:
    from causal_eval.adapters.mock import DATASET, DEFAULT_CONFIG

    def factory(saver: Any, recorder: TraceRecorder | None, run_id: str, seed: int) -> Any:
        def retrieve(state: RagState, config: RunnableConfig) -> dict:
            operation_started = perf_counter_ns()
            settings = config["configurable"]["causal_config"]["retrieval"]
            query = str(state["task"].get("query_id", 2))
            docs = deepcopy(DATASET)
            docs.sort(key=lambda d: d["id"] != query)
            if settings["strategy"] == "reverse":
                docs.reverse()
            elif settings["strategy"] == "random":
                import numpy as np

                np.random.default_rng(seed).shuffle(docs)
            if settings["reranking"]:
                docs.sort(key=lambda d: d["id"] != query)
            context = " ".join(str(d["text"]) for d in docs[: settings["top_k"]])[
                : settings["context_limit"]
            ]
            if recorder:
                recorder.record(
                    run_id,
                    "retrieval",
                    "rag.retrieve",
                    input=settings,
                    output={"context": context},
                    metadata={"latency_ns": perf_counter_ns() - operation_started},
                )
            return {"context": context}

        def answer(state: RagState) -> dict:
            operation_started = perf_counter_ns()
            query = str(state["task"].get("query_id", 2))
            quality = float(f"Fact {query}:" in state["context"])
            tokens = len(state["context"].split())
            metrics = {
                "task_success": quality,
                "task_quality": quality,
                "latency": 0.0,
                "token_usage": float(tokens),
                "execution_cost": tokens * 0.000001,
                "tool_call_count": 0.0,
                "failure_rate": 1 - quality,
            }
            if recorder:
                events = recorder.store.events(run_id)
                recorder.record(
                    run_id,
                    "llm",
                    "offline-rag-v1",
                    input={"context": state["context"]},
                    output={"answer": str(quality)},
                    metadata={
                        "token_usage": tokens,
                        "latency_ns": perf_counter_ns() - operation_started,
                    },
                    depends_on=[events[-1].event_id] if events else [],
                )
            return {"answer": str(quality), "metrics": metrics}

        builder = StateGraph(RagState)
        builder.add_node("before_retrieval", retrieve)
        builder.add_node("answer", answer)
        builder.add_edge(START, "before_retrieval")
        builder.add_edge("before_retrieval", "answer")
        builder.add_edge("answer", END)
        return builder.compile(checkpointer=saver, interrupt_before=["before_retrieval"])

    return LangGraphAdapter(
        factory,
        lambda task: {"task": task},
        DEFAULT_CONFIG,
        ["retrieval.top_k", "retrieval.strategy", "retrieval.reranking", "retrieval.context_limit"],
        isolated=True,
        environment={"dataset": deepcopy(DATASET), "model": "offline-rag-v1"},
    )
