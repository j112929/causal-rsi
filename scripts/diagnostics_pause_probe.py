"""Reproduce budget-pause analysis offline, using explicitly fake metering."""

import argparse
import json
import shutil
import socket
from pathlib import Path
from unittest.mock import patch

from retrieval_diagnostics.archive import Archive
from retrieval_diagnostics.experiment import analyze, run
from retrieval_diagnostics.v2 import config

from causal_eval.pilot.config import digest
from causal_eval.pilot.ledger import AmbiguousCall
from causal_eval.pilot.model import OfflineModel


def mock_meter(_self, messages, stage, seed, job, ledger):
    key = digest([job, "offline-pause-probe"])
    prior = ledger.call(key)
    if prior:
        if prior["status"] == "complete":
            return prior["raw_answer"]
        raise AmbiguousCall("Unknown fixture attempt not reissued")
    payload = {
        "real": False,
        "usage": None,
        "stage": stage,
        "billing": "OFFLINE MOCK, NOT REAL USD OR USAGE",
    }
    ledger.reserve(key, job, 0.001, payload)
    ledger.finish_call(
        key,
        "complete",
        0.001,
        {
            **payload,
            "raw_answer": '{"answer":"offline-probe"}',
            "usage": {"input_tokens": 100, "output_tokens": 5, "cached_tokens": 0},
            "duration_seconds": 0.001,
        },
    )
    return '{"answer":"offline-probe"}'


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    args = p.parse_args()
    root = args.root
    archive = Archive()
    plan = root / "plan"
    summaries = {}

    def blocked(*args, **kwargs):
        raise AssertionError("Probe must never use network")

    with (
        patch.object(socket.socket, "connect", blocked),
        patch.object(OfflineModel, "complete", mock_meter),
    ):
        for label, cap in [("first", 0), ("partial", 0.0015)]:
            out = root / "pause-probes" / label
            run(archive, plan, out, budget=cap, limit_questions=1, study=config(), phase="oracle")
            a = analyze(out / "raw", out / "paused-analysis")
            summaries[label] = a["progress"]
            assert (
                not a["complete_panel"]
                and not a["contrasts"]
                and a["progress"]["paused_budget"] == 1
            )
            assert a["usage_cost"]["http_attempts"] == 0
        out = root / "pause-probes/partial"
        legacy = root / "pause-probes/legacy/raw"
        shutil.copytree(out / "raw", legacy, dirs_exist_ok=True)
        path = legacy / "runs.jsonl"
        jobs = [json.loads(x) for x in path.read_text().splitlines()]
        for j in jobs:
            j.pop("wall_seconds", None)
            j.pop("packing_seconds", None)
            if j["status"] == "paused_budget":
                j["status"] = "pending"
        path.write_text("".join(json.dumps(j) + "\n" for j in jobs))
        a = analyze(legacy, legacy.parent / "analysis")
        summaries["legacy"] = a["progress"]
        assert any(
            g["local_latency"]["wall_seconds"]["unknown_records"] for g in a["groups"].values()
        )
        first = run(
            archive, plan, out, budget=0.1, limit_questions=1, study=config(), phase="oracle"
        )
        second = run(
            archive, plan, out, budget=0.1, limit_questions=1, study=config(), phase="oracle"
        )
        assert first == second and first["calls"] == 15
        a = analyze(out / "raw", out / "resumed-analysis")
        assert a["complete_panel"]
        summaries["resumed"] = a["progress"]
    result = {
        "passed": True,
        "actual_http_requests": 0,
        "metering": "All costs/usages in pause-probes are OFFLINE MOCK VALUES, not real calls or bills",
        "progress": summaries,
    }
    (root / "pause-probes/summary.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
