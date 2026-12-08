"""One offline-only entry for checked-in data, budgets, workflows and Oracle inputs."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=Path("artifacts/paper-study-v2-verified"))
    p.add_argument("--full-checks", action="store_true")
    p.add_argument(
        "--prepare-public-data",
        action="store_true",
        help="Only if shared assets are missing: free checksum-pinned public downloads",
    )
    a = p.parse_args()
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.setdefault("MPLCONFIGDIR", "/tmp/causal-mpl")
    env.setdefault("XDG_CACHE_HOME", "/tmp/causal-cache")
    steps = [
        ["scripts/paper_study.py", "--output", str(a.output), "budget"],
        ["scripts/paper_study.py", "--output", str(a.output), "validate"],
        ["scripts/diagnose_retrieval_v2.py", "--output", str(a.output / "oracle"), "prepare"],
        ["scripts/diagnose_retrieval_v2.py", "--output", str(a.output / "oracle"), "validate"],
    ]
    if a.prepare_public_data and not all(
        (Path("data/confirmation-v2") / name).exists()
        for name in ["corpus.json.gz", "index.json.gz"]
    ):
        steps.insert(0, ["scripts/paper_fetch_sources.py", "--build-shared-assets"])
    steps.append(["scripts/paper_shared_setup.py", "--output", str(a.output / "shared-setup.json")])
    if a.full_checks:
        steps.extend(
            [
                ["-m", "pytest", "-q", "--junitxml=" + str(a.output / "tests.xml")],
                ["scripts/paper_clean_check.py", "--output", str(a.output)],
                ["scripts/paper_report_v2.py", "--root", str(a.output)],
            ]
        )
    a.output.mkdir(parents=True, exist_ok=True)
    for i, step in enumerate(steps):
        with (a.output / f"reproduce-{i}.log").open("w") as f:
            subprocess.run(
                [sys.executable, *step], env=env, stdout=f, stderr=subprocess.STDOUT, check=True
            )
    status = {
        "workflow": json.loads((a.output / "validation.json").read_text())["passed"],
        "oracle_inputs": json.loads((a.output / "oracle/offline/validation.json").read_text())[
            "passed"
        ],
        "paid_model_calls": 0,
    }
    if a.full_checks:
        status["clean_environment"] = json.loads((a.output / "clean-environment.json").read_text())[
            "passed"
        ]
        if not status["clean_environment"]:
            raise RuntimeError("Clean environment checks failed; see saved logs")
    (a.output / "reproduction.json").write_text(json.dumps(status, indent=2))
    print(json.dumps(status))


if __name__ == "__main__":
    main()
