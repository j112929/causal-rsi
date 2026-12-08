import io
import json
import zipfile
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from causal_eval.core.schemas import AgentSnapshot
from causal_eval.pilot.config import digest
from causal_eval.pilot.data import load_data
from causal_eval.snapshot.serializer import StateSerializer
from causal_eval.snapshot.store import SnapshotStore


class Archive:
    def __init__(
        self, path=Path("experiments/pilot-v1/real-evidence.zip"), data=Path("data/pilot-v1")
    ):
        self.path = Path(path)
        self.zip = zipfile.ZipFile(path)
        self.manifest = self.read("raw/manifest.json")
        self.runs = self.lines("raw/runs.jsonl")
        self.calls = self.lines("raw/calls.jsonl")
        self.questions, self.retriever, self.dataset = load_data(Path(data))
        if self.manifest["dataset"]["files"] != self.dataset["files"]:
            raise ValueError("Pilot dataset differs from archive")
        self.by_question = {q["id"]: q for q in self.questions}
        self.by_call = defaultdict(list)
        for c in self.calls:
            self.by_call[c["job"]].append(c)
        self.prefixes = sorted(
            [r for r in self.runs if r["stage"] == "main" and r["kind"] == "prefix"],
            key=lambda r: (r["task_id"], r["prefix_id"]),
        )
        if len(self.prefixes) != 150:
            raise ValueError("Need complete 150 historical prefixes")
        self.identity = {
            "archive_sha256": sha256(self.path.read_bytes()).hexdigest(),
            "pilot_protocol": self.manifest["protocol_hash"],
            "pilot_source": self.manifest["source_hash"],
            "corpus_sha256": self.dataset["files"]["corpus.json"],
            "questions_sha256": self.dataset["files"]["questions.json"],
            "prompt_hash": digest(
                [self.manifest["protocol"]["prompts"], self.manifest["protocol"]["system"]]
            ),
            "model": self.manifest["protocol"]["model"],
        }

    def read(self, name):
        return json.loads(self.zip.read("pilot-real/" + name))

    def lines(self, name):
        return [json.loads(x) for x in self.zip.read("pilot-real/" + name).splitlines()]

    def restore(self, prefix):
        reference = prefix["snapshots"]["after_read"]
        snap = AgentSnapshot.model_validate(
            StateSerializer.loads(self.zip.read("pilot-real/snapshots/" + reference + ".json"))
        )
        if snap.content_hash != reference or SnapshotStore.digest(snap) != reference:
            raise ValueError("Snapshot integrity failed")
        state = deepcopy(snap.agent_state)
        if digest(state) != digest(prefix["boundary_states"]["after_read"]):
            raise ValueError("Boundary differs from frozen snapshot")
        if state["cursor"] != 3 or state["pending_steps"] != ["retrieval_final", "answer"]:
            raise ValueError("Wrong boundary")
        if state["rng"] != snap.rng_state:
            raise ValueError("Incomplete local RNG")
        return state

    def audit(self):
        frozen = zipfile.ZipFile(io.BytesIO(self.zip.read("pilot-real/frozen-source.zip")))
        files = []
        for name in frozen.namelist():
            if name.startswith("causal-rsi/src/") and name.endswith(".py"):
                p = Path(name.removeprefix("causal-rsi/"))
                files.append(
                    {
                        "file": str(p),
                        "frozen_sha256": sha256(frozen.read(name)).hexdigest(),
                        "current_sha256": sha256(p.read_bytes()).hexdigest()
                        if p.exists()
                        else None,
                        "identical": p.exists() and p.read_bytes() == frozen.read(name),
                    }
                )
        required = ["agent.py", "data.py", "config.py", "tokenizer.py"]
        assert all(
            next(x for x in files if x["file"] == "src/causal_eval/pilot/" + n)["identical"]
            for n in required
        )
        return {
            "identity": self.identity,
            "source_comparison": files,
            "reuse": "Frozen snapshot and exact historical prompts/data; unchanged agent/data/config/tokenizer semantics. Current metered model client/ledger reused for new calls; no optional cache key configured. Historical requests are never relabelled as new calls.",
            "applicable_AGENTS": "No AGENTS.md found at workspace/repository ancestors or touched subtrees.",
        }
