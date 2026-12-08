import fcntl
import json
import subprocess
from collections.abc import Callable
from copy import deepcopy
from importlib.metadata import distributions
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from causal_eval.pilot.agent import BOUNDARY_CURSOR, FixedAgent
from causal_eval.pilot.config import CHECKPOINTS, PilotConfig, digest
from causal_eval.pilot.data import load_data, score
from causal_eval.pilot.ledger import BudgetStop, Ledger, job_key
from causal_eval.pilot.model import OfflineModel, OpenAIModel
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.recorder import TraceRecorder
from causal_eval.trace.store import TraceStore


def source_identity() -> dict:
    root = Path(__file__).resolve().parents[1]
    hashes = {str(p.relative_to(root)): digest(p.read_text()) for p in sorted(root.rglob("*.py"))}
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, stderr=subprocess.DEVNULL, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    return {
        "source_hash": digest(hashes),
        "source_file_hashes": hashes,
        "git_commit": commit,
        "dependencies": {d.metadata["Name"]: d.version for d in distributions()},
    }


class PilotRunner:
    def __init__(
        self,
        config: PilotConfig,
        data: Path,
        output: Path,
        real: bool = False,
        approved: bool = False,
        model: Any = None,
    ):
        self.live_boundaries: dict[str, dict] = {}
        self.normal_sources: dict[str, str] = {}
        self.config, self.output, self.real = config, output, real
        self.questions, retriever, dataset = load_data(data)
        retriever.limit = config.document_tokens
        if (
            dataset["revision"] != config.dataset_revision
            or dataset["seed"] != config.seed
            or dataset["source_sha256"] != config.dataset_sha256
        ):
            raise ValueError("Dataset/protocol mismatch")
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
        self.ledger = Ledger(output / "pilot.sqlite", manifest, config.budget_usd)
        self.model = model or (OpenAIModel(config, approved) if real else OfflineModel())
        if self.model.real != real:
            raise ValueError("Model/backend mismatch")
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

    def close(self) -> None:
        self.ledger.export(self.output / "raw")
        if hasattr(self.model, "client"):
            self.model.client.close()
        fcntl.flock(self.lock, fcntl.LOCK_UN)
        self.lock.close()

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
        return {
            "stage": stage,
            "task_id": question["id"],
            "method": method,
            "prefix_id": prefix,
            "checkpoint": checkpoint,
            "arm": arm,
            "kind": kind,
            "config_hash": self.ledger.manifest["protocol_hash"],
        }

    def execute(self, identity: dict, action: Callable, blocked: str | None = None) -> dict:
        key = job_key(identity)
        prior = self.ledger.job(key)
        if prior and prior["status"] not in {"paused", "running", "queued"}:
            return prior
        if prior and prior["status"] == "running":
            prior.update(
                status="interrupted",
                correct=0,
                error="Process interrupted; unknown calls never automatically duplicated",
            )
            self.ledger.save_job(prior)
            return prior
        record = {**identity, "run_id": key, "status": "running", "correct": 0}
        self.ledger.save_job(record)
        started = perf_counter()
        if blocked:
            record.update(status="blocked", error=blocked)
        else:
            try:
                record.update(action(key))
                record["status"] = "complete"
            except BudgetStop:
                record.update(status="paused", error="Budget reservation stopped before API call")
                record["wall_seconds"] = (
                    perf_counter() - started + (prior or {}).get("wall_seconds", 0)
                )
                self.ledger.save_job(record)
                raise
            except Exception as exc:  # noqa: BLE001 - persist every workflow failure
                record.update(status="failed", error=type(exc).__name__ + ": " + str(exc))
                self.ledger.event(key, "failure", error=record["error"])
                self.agent.trace(key, "error", "pilot_runner", {}, {"error": record["error"]})
        record["wall_seconds"] = perf_counter() - started + (prior or {}).get("wall_seconds", 0)
        if "reached" not in record:
            reached = {cp: False for cp in CHECKPOINTS}
            for event in self.ledger.events(key):
                if event["kind"] in {"boundary", "snapshot_save"}:
                    reached[event["checkpoint"]] = True
            record["reached"] = reached
        self.ledger.save_job(record)
        return record

    def seed(self, *parts: Any) -> int:
        return int(digest([self.config.seed, *parts])[:8], 16) % 2**31

    def outcome(self, state: dict, question: dict, key: str) -> dict:
        grading = score(state["raw_answer"], question["answer"])
        self.agent.trace(key, "outcome", "exact_match", {}, grading)
        return {
            "correct": grading["correct"],
            "grading": grading,
            "state_hash": digest(state),
            "executed_steps": state["executed_steps"],
            "answer_state": state,
            "reached": {cp: state["cursor"] >= pos for cp, pos in BOUNDARY_CURSOR.items()},
        }

    def full(self, stage: str, questions: list[dict], repetitions: int = 6) -> None:
        for question in questions:
            rng = np.random.default_rng(self.seed(stage, question["id"], "assignment"))
            arms = rng.permutation(["A"] * (repetitions // 2) + ["B"] * (repetitions // 2))
            for i, arm in enumerate(arms):
                identity = self.identity(stage, question, "full", i, "", str(arm))

                def action(key: str, q=question, index=i, assigned=str(arm)) -> dict:
                    state = self.agent.initial(q, self.seed(stage, q["id"], "full", index))
                    # Fixed pre-intervention workflow; checkpoint state is only audited, not saved.
                    reached: dict[str, bool] = {}

                    def observe(cp: str, state: dict) -> None:
                        reached[cp] = True
                        self.ledger.event(key, "boundary", checkpoint=cp, state_hash=digest(state))

                    final = self.agent.advance(state, key, assigned, boundary=observe)
                    return self.outcome(final, q, key)

                self.execute(identity, action)

    def prefixes(self, stage: str, question: dict, index: int) -> dict:
        identity = self.identity(stage, question, "prefix", index, "", "", "prefix")

        def action(key: str) -> dict:
            refs, states = {}, {}
            state = self.agent.initial(question, self.seed(stage, question["id"], "prefix", index))

            def capture(cp: str, current: dict) -> None:
                states[cp] = current
                self.live_boundaries.setdefault(key, {})[cp] = deepcopy(current)
                self.normal_sources[key] = "in_memory"
                refs[cp] = self.agent.capture(current, cp, key)

            self.agent.advance(state, key, stop=3, boundary=capture)
            return {
                "snapshots": refs,
                "boundary_states": states,
                "reached": {cp: True for cp in CHECKPOINTS},
            }

        return self.execute(identity, action)

    def rebuild_prefix(self, prefix: dict, question: dict, stage: str, index: int) -> None:
        """Reconstruct an unaffected prefix from its exact raw calls, never from snapshots.

        This permits process-resume correctness checks without falsely labelling disk
        restores as normal continuation or generating another paid prefix realization.
        """
        key = prefix["run_id"]
        records = self.ledger.events(key) + [
            c for c in self.ledger.calls() if c["job"] == key and c["status"] == "complete"
        ]
        original = self.agent.model

        class RecordedPrefix:
            name = original.name

            def complete(
                self, messages: list[dict], step: str, seed: int, job_id: str, ledger: Ledger
            ) -> str:
                matches = [
                    r
                    for r in records
                    if r.get("stage") == step
                    and r.get("seed") == seed
                    and r.get("messages") == messages
                ]
                if not matches:
                    raise ValueError(
                        "Cannot reconstruct prefix without exact recorded input/output"
                    )
                record = matches[0]
                raw = record.get("raw_answer", record.get("response"))
                if not isinstance(raw, str):
                    raise TypeError("Missing raw prefix response")
                return raw

        states = {}
        started = perf_counter()
        try:
            self.agent.model = RecordedPrefix()
            state = self.agent.initial(question, self.seed(stage, question["id"], "prefix", index))
            self.agent.advance(state, key, stop=3, boundary=lambda cp, s: states.update({cp: s}))
        finally:
            self.agent.model = original
        self.live_boundaries[key] = states
        self.normal_sources[key] = "reconstructed_from_exact_unaffected_prefix_calls"
        self.ledger.event(
            key,
            "prefix_reconstruction",
            duration_seconds=perf_counter() - started,
            snapshot_state_used=False,
            paid_calls=0,
        )

    def branches(
        self, stage: str, questions: list[dict], prefix_count: int = 3, recovery: bool = False
    ) -> None:
        for question in questions:
            for index in range(prefix_count):
                prefix = self.prefixes(stage, question, index)
                if (
                    recovery
                    and prefix["status"] == "complete"
                    and prefix["run_id"] not in self.live_boundaries
                ):
                    pending = [
                        self.ledger.job(
                            job_key(
                                self.identity(stage, question, "recovery", index, cp, "A", "normal")
                            )
                        )
                        for cp in CHECKPOINTS
                    ]
                    if any(r is None or r["status"] in {"queued", "paused"} for r in pending):
                        self.rebuild_prefix(prefix, question, stage, index)
                for cp in CHECKPOINTS:
                    variants = (
                        [("normal", "A"), ("restored", "A")]
                        if recovery
                        else [("restored", "A"), ("restored", "B")]
                    )
                    # Randomized execution order independent of question/prefix generation.
                    rng = np.random.default_rng(
                        self.seed(stage, question["id"], index, cp, "order")
                    )
                    for v in rng.permutation(len(variants)):
                        kind, arm = variants[v]
                        identity = self.identity(
                            stage, question, "recovery" if recovery else cp, index, cp, arm, kind
                        )
                        # Earlier valid boundaries remain usable even if a later prefix step failed.
                        refs = prefix.get("snapshots", {})
                        # Recover captures persisted before a prefix failure from its event ledger.
                        if cp not in refs:
                            for event in self.ledger.events(prefix["run_id"]):
                                if event["kind"] == "snapshot_save":
                                    refs[event["checkpoint"]] = event["hash"]
                        blocked = (
                            None
                            if cp in refs
                            else "Prefix never reached boundary: "
                            + prefix.get("error", prefix["status"])
                        )

                        def action(
                            key: str,
                            checkpoint=cp,
                            mode=kind,
                            assigned=arm,
                            prefix=prefix,
                            refs=refs,
                            question=question,
                        ) -> dict:
                            if mode == "normal":
                                # This is the actual in-memory boundary capture, not a disk restore.
                                live = self.live_boundaries.get(prefix["run_id"], {})
                                if checkpoint not in live:
                                    raise ValueError(
                                        "Genuine normal continuation lost after process interruption; no disk substitute permitted"
                                    )
                                initial = deepcopy(live[checkpoint])
                                source = self.normal_sources[prefix["run_id"]]
                            else:
                                initial = self.agent.restore(refs[checkpoint], key, checkpoint)
                                source = "verified_snapshot"
                            input_hash = digest(initial)
                            final = self.agent.advance(initial, key, assigned)
                            return {
                                **self.outcome(final, question, key),
                                "prefix_run_id": prefix["run_id"],
                                "snapshot_hash": refs[checkpoint],
                                "input_state_hash": input_hash,
                                "normal_source": source,
                            }

                        self.execute(identity, action, blocked)

    def schedule(self, stage: str) -> list[dict]:
        questions = self.questions[: 2 if stage == "smoke" else 10 if stage == "recovery" else 50]
        result: list[dict] = []
        if stage != "recovery":
            repetitions = 2 if stage == "smoke" else 6
            for q in questions:
                rng = np.random.default_rng(self.seed(stage, q["id"], "assignment"))
                arms = rng.permutation(["A"] * (repetitions // 2) + ["B"] * (repetitions // 2))
                result.extend(
                    self.identity(stage, q, "full", i, "", str(arm)) for i, arm in enumerate(arms)
                )
        for q in questions:
            for index in range(3 if stage == "main" else 1):
                result.append(self.identity(stage, q, "prefix", index, "", "", "prefix"))
                for cp in CHECKPOINTS:
                    for kind, arm in (
                        [("normal", "A"), ("restored", "A")]
                        if stage == "recovery"
                        else [("restored", "A"), ("restored", "B")]
                    ):
                        result.append(
                            self.identity(
                                stage,
                                q,
                                "recovery" if stage == "recovery" else cp,
                                index,
                                cp,
                                arm,
                                kind,
                            )
                        )
        return result

    def run(self, stage: str) -> dict:
        if stage not in {"smoke", "recovery", "main"}:
            raise ValueError("Unknown stage")
        if self.real:
            previous = {"recovery": "smoke", "main": "recovery"}.get(stage)
            if previous and not self.ledger.meta(previous + "_gate"):
                raise ValueError(f"{previous} stage has not passed in this same manifest")
        questions = self.questions[: 2 if stage == "smoke" else 10 if stage == "recovery" else 50]
        for identity in self.schedule(stage):
            key = job_key(identity)
            if self.ledger.job(key) is None:
                self.ledger.save_job({**identity, "run_id": key, "status": "queued", "correct": 0})
        try:
            if stage == "smoke":
                self.full(stage, questions, repetitions=2)
                self.branches(stage, questions, prefix_count=1)
            elif stage == "recovery":
                self.branches(stage, questions, prefix_count=1, recovery=True)
            else:
                self.full(stage, questions)
                self.branches(stage, questions)
        except BudgetStop:
            self.ledger.export(self.output / "raw")
            return {"status": "budget_paused", "stage": stage}
        jobs = self.ledger.jobs(stage)
        passed = all(r["status"] == "complete" for r in jobs)
        restoration = []
        if stage == "recovery":
            for question in questions:
                for cp in CHECKPOINTS:
                    pairs = [
                        r
                        for r in jobs
                        if r["method"] == "recovery"
                        and r["task_id"] == question["id"]
                        and r["checkpoint"] == cp
                    ]
                    hashes = {r.get("input_state_hash") for r in pairs}
                    same = len(pairs) == 2 and len(hashes) == 1 and None not in hashes
                    normal = next((r for r in pairs if r["kind"] == "normal"), {})
                    genuine = normal.get("normal_source") in {
                        "in_memory",
                        "reconstructed_from_exact_unaffected_prefix_calls",
                    }
                    patterns = [
                        [e["step"] for e in self.ledger.events(r["run_id"]) if e["kind"] == "step"]
                        for r in pairs
                    ]
                    pattern_match = len(patterns) == 2 and patterns[0] == patterns[1]
                    passed = passed and same and genuine and pattern_match
                    restoration.append(
                        {
                            "task_id": question["id"],
                            "checkpoint": cp,
                            "same_input_state": same,
                            "independent_normal_path": genuine,
                            "normal_source": normal.get("normal_source"),
                            "same_suffix_step_order": pattern_match,
                            "runs": [r["run_id"] for r in pairs],
                        }
                    )
        if not self.real:
            passed = passed and all(
                r.get("state_hash")
                == next(
                    (
                        s.get("state_hash")
                        for s in jobs
                        if s["task_id"] == r["task_id"]
                        and s["checkpoint"] == r["checkpoint"]
                        and s["kind"] == "normal"
                    ),
                    None,
                )
                for r in jobs
                if r["method"] == "recovery" and r["kind"] == "restored"
            )
        self.ledger.meta(stage + "_gate", passed)
        summary = {
            "stage": stage,
            "backend": self.ledger.manifest["backend"],
            "status": "complete",
            "gate_passed": passed,
            "jobs": len(jobs),
            "restoration": restoration,
        }
        self.ledger.meta(stage + "_summary", summary)
        self.ledger.export(self.output / "raw")
        (self.output / f"{stage}-summary.json").write_text(json.dumps(summary, indent=2))
        return summary
