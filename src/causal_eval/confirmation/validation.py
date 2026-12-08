import json
from pathlib import Path

from causal_eval.confirmation.config import ConfirmationConfig
from causal_eval.confirmation.runner import ConfirmationRunner
from causal_eval.pilot.config import digest
from causal_eval.pilot.runner import source_identity


def validate(config: ConfirmationConfig, data: Path, output: Path) -> dict:
    runner = ConfirmationRunner(config, data, output)
    try:
        result = runner.run_phase("smoke")
        rows = runner.ledger.jobs("smoke")
        events = runner.ledger.events()
        saves = [e for e in events if e["kind"] == "snapshot_save"]
        checks = {
            "smoke_execution": result["gate_passed"],
            "late_boundary_only": len(saves) == 6
            and all(e["checkpoint"] == "after_read" for e in saves),
            "no_real_http_calls": len(runner.ledger.calls()) == 0,
            "no_final_retrieval_in_prefix": all(
                e["step"] != "retrieval_final"
                for e in events
                if e["kind"] == "retrieval"
                and any(r["run_id"] == e["job"] and r["method"] == "prefix" for r in rows)
            ),
            "60_fixture_model_steps": sum(e["kind"] == "model" for e in events) == 60,
        }
        before = (len(rows), len(events))
        runner.run_phase("smoke")
        # Method-block provenance events can repeat, but actual jobs/model/retrieval calls cannot.
        checks["dedup_jobs"] = len(runner.ledger.jobs("smoke")) == before[0]
        checks["dedup_model_steps"] = (
            sum(e["kind"] == "model" for e in runner.ledger.events()) == 60
        )
        q = runner.phase_questions("smoke")[0]
        prefix = next(r for r in rows if r["method"] == "prefix" and r["task_id"] == q["id"])
        ref = prefix["snapshots"]["after_read"]
        a = runner.agent.restore(ref, prefix["run_id"], "after_read")
        original = digest(a)
        a["messages"][0]["content"] = "fork mutation"
        checks["branch_isolation"] = (
            digest(runner.agent.restore(ref, prefix["run_id"], "after_read")) == original
        )
        ids = runner.ledger.manifest["dataset"]
        checks["old_50_excluded"] = not set(ids["question_ids"]) & set(ids["excluded_pilot_ids"])
        identity = source_identity()
        report = {
            "passed": all(checks.values()),
            "checks": checks,
            "protocol_hash": digest(config.identity()),
            "source_hash": identity["source_hash"],
            "dependency_hash": digest(identity["dependencies"]),
            "dataset_manifest_hash": runner.ledger.manifest["dataset_manifest_hash"],
            "backend": "offline-fixture",
            "real_calls": 0,
            "scope": "state/schedule/isolation/ledger correctness, not statistical or real-model evidence",
        }
        (output / "validation.json").write_text(json.dumps(report, indent=2))
        return report
    finally:
        runner.close()
