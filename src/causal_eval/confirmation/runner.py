import fcntl
import json
from pathlib import Path
from typing import Any

import numpy as np

from causal_eval.confirmation.config import ConfirmationConfig, cache_namespace
from causal_eval.confirmation.data import load_data
from causal_eval.pilot.agent import FixedAgent
from causal_eval.pilot.config import digest
from causal_eval.pilot.ledger import BudgetStop, Ledger, job_key
from causal_eval.pilot.model import OfflineModel, OpenAIModel
from causal_eval.pilot.runner import PilotRunner, source_identity
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.recorder import TraceRecorder
from causal_eval.trace.store import TraceStore


class ConfirmationRunner(PilotRunner):
    config: ConfirmationConfig
    """Physically independent full/snapshot blocks; reuse agent and transactional ledger."""

    def __init__(
        self,
        config: ConfirmationConfig,
        data: Path,
        output: Path,
        real: bool = False,
        approved: bool = False,
        model: Any = None,
    ):
        self.config = config
        self.output = output
        self.real = real
        self.live_boundaries = {}
        self.normal_sources = {}
        self.questions, retriever, dataset = load_data(data)
        retriever.limit = config.document_tokens
        if dataset["seed"] != config.seed or dataset["source_sha256"] != config.dataset_sha256:
            raise ValueError("Study/data mismatch")
        output.mkdir(parents=True, exist_ok=True)
        self.lock = (output / "runner.lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = {
            "protocol": config.identity(),
            "protocol_hash": digest(config.identity()),
            "dataset": dataset,
            "dataset_manifest_hash": digest(dataset),
            "backend": "real" if real else "offline-fixture",
            **source_identity(),
        }
        self.ledger = Ledger(output / "study.sqlite", manifest, config.budget_usd)
        self.model = model or (OpenAIModel(config, approved) if real else OfflineModel())
        if self.model.real != real:
            raise ValueError("Backend mismatch")
        self.agent = FixedAgent(
            config,
            retriever,
            self.model,
            self.ledger,
            SnapshotStore(output / "snapshots"),
            TraceRecorder(TraceStore(output / "traces.sqlite")),
            {
                "protocol": manifest["protocol_hash"],
                "dataset": digest(dataset),
                "source": manifest["source_hash"],
                "backend": manifest["backend"],
            },
        )

    def identity(
        self,
        stage: str,
        question: dict,
        method: str,
        prefix: int,
        checkpoint: str,
        arm: str,
        kind: str = "run",
    ) -> dict:
        row = super().identity(stage, question, method, prefix, checkpoint, arm, kind)
        row.update(
            study="confirmation-v2",
            backend=self.ledger.manifest["backend"],
            dataset_hash=self.ledger.manifest["dataset_manifest_hash"],
        )
        return row

    def prefixes(self, stage: str, question: dict, index: int) -> dict:
        identity = self.identity(stage, question, "prefix", index, "", "", "prefix")

        def action(key: str) -> dict:
            state = self.agent.initial(question, self.seed(stage, question["id"], "prefix", index))
            state = self.agent.advance(state, key, stop=3)
            reference = self.agent.capture(state, "after_read", key)
            return {
                "snapshots": {"after_read": reference},
                "boundary_states": {"after_read": state},
                "reached": {"after_read": True},
            }

        return self.execute(identity, action)

    def snapshot_block(self, stage: str, question: dict) -> None:
        for index in range(3):
            prefix = self.prefixes(stage, question, index)
            refs = prefix.get("snapshots", {})
            if not refs:
                for e in self.ledger.events(prefix["run_id"]):
                    if e["kind"] == "snapshot_save" and e["checkpoint"] == "after_read":
                        refs["after_read"] = e["hash"]
            arms = np.random.default_rng(
                self.seed(stage, question["id"], index, "arm_order")
            ).permutation(["A", "B"])
            reference = refs.get("after_read")
            for arm in arms:
                identity = self.identity(
                    stage, question, "after_read", index, "after_read", str(arm), "restored"
                )

                def action(key: str, assigned=str(arm), parent=prefix, reference=reference) -> dict:
                    state = self.agent.restore(reference, key, "after_read")
                    before = digest(state)
                    final = self.agent.advance(state, key, assigned)
                    return {
                        **self.outcome(final, question, key),
                        "prefix_run_id": parent["run_id"],
                        "snapshot_hash": reference,
                        "input_state_hash": before,
                    }

                blocked = (
                    None
                    if "after_read" in refs
                    else "Prefix did not reach after_read: " + prefix.get("error", prefix["status"])
                )
                self.execute(identity, action, blocked)

    def phase_questions(self, phase: str) -> list[dict]:
        ids = self.ledger.manifest["dataset"]["cohorts"][phase]
        by_id = {q["id"]: q for q in self.questions}
        return [by_id[qid] for qid in ids]

    def block_orders(self, phase: str, questions: list[dict]) -> dict:
        # Exactly balanced first-method assignment within each even-sized cohort.
        n = len(questions)
        rng = np.random.default_rng(self.seed(phase, "method_order"))
        first = rng.permutation(["full"] * (n // 2) + ["snapshot"] * (n - n // 2))
        return {
            q["id"]: ([str(method), "snapshot" if method == "full" else "full"])
            for q, method in zip(questions, first, strict=True)
        }

    def schedule_phase(self, phase: str) -> list[dict]:
        result: list[dict] = []
        for q in self.phase_questions(phase):
            arms = np.random.default_rng(self.seed(phase, q["id"], "assignment")).permutation(
                ["A"] * 3 + ["B"] * 3
            )
            result.extend(
                self.identity(phase, q, "full", i, "", str(arm)) for i, arm in enumerate(arms)
            )
            for i in range(3):
                result.append(self.identity(phase, q, "prefix", i, "", "", "prefix"))
                result.extend(
                    self.identity(phase, q, "after_read", i, "after_read", a, "restored")
                    for a in ["A", "B"]
                )
        return result

    def run_phase(self, phase: str) -> dict:
        if phase not in {"smoke", "cost", "confirmation"}:
            raise ValueError("Unknown phase")
        if self.real and phase != "smoke" and not self.ledger.meta("smoke_gate"):
            raise ValueError("Real smoke gate has not passed")
        if self.real and phase == "confirmation" and not self.ledger.meta("cost_gate"):
            raise ValueError("Independent cost execution has not passed")
        questions = self.phase_questions(phase)
        orders = self.block_orders(phase, questions)
        self.ledger.meta(phase + "_method_order", orders)
        for identity in self.schedule_phase(phase):
            key = job_key(identity)
            if self.ledger.job(key) is None:
                self.ledger.save_job({**identity, "run_id": key, "status": "queued", "correct": 0})
        try:
            for q in questions:
                for method in orders[q["id"]]:
                    if hasattr(self.model, "config"):
                        self.model.config = self.config.model_copy(
                            update={"prompt_cache_key": cache_namespace(self.config, phase, method)}
                        )
                    self.ledger.event(
                        "phase:" + phase,
                        "method_block",
                        question=q["id"],
                        method=method,
                        cache_namespace=cache_namespace(self.config, phase, method),
                    )
                    if method == "full":
                        self.full(phase, [q])
                    else:
                        self.snapshot_block(phase, q)
        except BudgetStop:
            self.ledger.export(self.output / "raw")
            return {"phase": phase, "status": "budget_paused", "gate_passed": False}
        rows = self.ledger.jobs(phase)
        passed = all(r["status"] == "complete" for r in rows)
        self.ledger.meta(phase + "_gate", passed)
        result = {
            "phase": phase,
            "backend": self.ledger.manifest["backend"],
            "status": "complete",
            "gate_passed": passed,
            "jobs": len(rows),
            "questions": len(questions),
            "late_checkpoint_only": True,
        }
        self.ledger.meta(phase + "_summary", result)
        self.ledger.export(self.output / "raw")
        (self.output / f"{phase}-summary.json").write_text(json.dumps(result, indent=2))
        return result
