import json
import os
import subprocess
import sys
from pathlib import Path


def test_all_cli_commands(tmp_path):
    project = Path(__file__).resolve().parents[2]
    data = tmp_path / "artifacts"

    def cli(*arguments):
        process = subprocess.run(
            [sys.executable, "-m", "causal_eval.cli", "--data-dir", str(data), *arguments],
            cwd=project,
            text=True,
            capture_output=True,
            check=True,
            env={**os.environ, "LANGCHAIN_TRACING_V2": "false"},
        )
        return process.stdout

    traced = json.loads(cli("trace", "--config", "configs/rag.yaml"))
    snapshot = json.loads(cli("snapshot", "--run-id", traced["run_id"]))
    replayed = json.loads(cli("replay", "--snapshot-id", snapshot["snapshot_id"]))
    assert replayed["outcome"]["metrics"]["task_quality"] == 1
    historical = json.loads(
        cli(
            "replay",
            "--snapshot-id",
            snapshot["snapshot_id"],
            "--mode",
            "recorded",
            "--recorded-run-id",
            traced["run_id"],
        )
    )
    assert historical["outcome"]["metrics"] == traced["metrics"]
    experiment = json.loads(cli("experiment", "--config", "configs/rag.yaml"))
    report = json.loads(cli("report", "--experiment-id", experiment["experiment_id"]))
    assert report["estimates"][0]["effect"] == -1
    assert "| task_quality |" in cli(
        "report", "--experiment-id", experiment["experiment_id"], "--format", "markdown"
    )
    resumed = json.loads(
        cli(
            "experiment", "--config", "configs/rag.yaml", "--resume-id", experiment["experiment_id"]
        )
    )
    assert resumed["records"] == experiment["records"]
