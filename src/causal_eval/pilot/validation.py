import json
from copy import deepcopy
from pathlib import Path

from causal_eval.pilot.config import CHECKPOINTS, PilotConfig, digest
from causal_eval.pilot.runner import PilotRunner


def validate(config: PilotConfig, data: Path, output: Path) -> dict:
    runner = PilotRunner(config, data, output, real=False)
    checks = {}
    try:
        checks["offline_smoke"] = runner.run("smoke")["gate_passed"]
        checks["offline_recovery_10_questions"] = runner.run("recovery")["gate_passed"]
        prefixes = [
            r
            for r in runner.ledger.jobs("recovery")
            if r["method"] == "prefix" and r["status"] == "complete"
        ]
        prefix = prefixes[0]
        for cp in CHECKPOINTS:
            ref = prefix["snapshots"][cp]
            key = prefix["run_id"]
            a = runner.agent.restore(ref, key, cp)
            original = digest(a)
            fork = deepcopy(a)
            fork["messages"][0]["content"] = "mutated fork"
            checks[cp + "_isolation"] = digest(runner.agent.restore(ref, key, cp)) == original
            first = runner.agent.advance(a, key, "A")
            second = runner.agent.advance(runner.agent.restore(ref, key, cp), key, "A")
            checks[cp + "_repeated_restore"] = digest(first) == digest(second)
        ref = prefix["snapshots"][CHECKPOINTS[-1]]
        path = runner.agent.snapshots.path / f"{ref}.json"
        original_bytes = path.read_bytes()
        try:
            value = json.loads(original_bytes)
            value["agent_state"]["cursor"] = 99
            path.write_text(json.dumps(value))
            try:
                runner.agent.restore(ref, prefix["run_id"], CHECKPOINTS[-1])
                checks["integrity_failure_detected"] = False
            except ValueError:
                checks["integrity_failure_detected"] = True
            except Exception as exc:  # noqa: BLE001 - SnapshotError also signals expected integrity rejection
                checks["integrity_failure_detected"] = type(exc).__name__ == "SnapshotError"
        finally:
            path.write_bytes(original_bytes)
        report = {
            "passed": all(checks.values()),
            "checks": checks,
            "backend": "offline-fixture",
            "protocol_hash": runner.ledger.manifest["protocol_hash"],
            "dataset_manifest_hash": runner.ledger.manifest["dataset_manifest_hash"],
            "source_hash": runner.ledger.manifest["source_hash"],
            "dependency_hash": digest(runner.ledger.manifest["dependencies"]),
            "scope": "State/order/isolation correctness only; no real answers, costs, or causal results",
            "real_execution": "NOT RUN",
        }
        (output / "validation.json").write_text(json.dumps(report, indent=2))
        return report
    finally:
        runner.close()
