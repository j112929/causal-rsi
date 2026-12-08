"""Fresh uv environment + no-key/no-network tests, without mutating the active venv."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("artifacts/paper-study-v2-verified"))
    args = parser.parse_args()
    dest = Path(tempfile.mkdtemp(prefix="causal-paper-clean-", dir="/tmp"))
    names = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
        )
        .decode()
        .split("\0")
    )
    copied = 0
    for name in names:
        if not name:
            continue
        path = Path(name)
        if not path.is_file() or (
            path.suffix == ".zip" and name != "experiments/pilot-v1/real-evidence.zip"
        ):
            continue
        if name.startswith("experiments/") and name != "experiments/pilot-v1/real-evidence.zip":
            continue
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
    for name in ["corpus.json.gz", "index.json.gz"]:
        source = Path("data/confirmation-v2") / name
        if source.exists():
            shutil.copy2(source, dest / source)
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.pop("PYTHONPATH", None)
    env.update(
        UV_OFFLINE="true",
        UV_CACHE_DIR="/tmp/causal-uv-cache",
        UV_PROJECT_ENVIRONMENT=str(dest / ".venv"),
        MPLCONFIGDIR="/tmp/causal-clean-mpl",
        XDG_CACHE_HOME="/tmp/causal-clean-cache",
    )
    commands = [
        ["uv", "sync", "--locked", "--extra", "pilot", "--python", sys.executable],
        [str(dest / ".venv/bin/python"), "-m", "pytest", "-q"],
        [
            str(dest / ".venv/bin/python"),
            "scripts/paper_study.py",
            "--output",
            "artifacts/clean-workflows",
            "validate",
        ],
    ]
    results = []
    for i, cmd in enumerate(commands):
        log = dest / f"check-{i}.log"
        with log.open("w") as f:
            proc = subprocess.run(
                cmd, cwd=dest, env=env, stdout=f, stderr=subprocess.STDOUT, check=False
            )
        results.append({"command": cmd, "returncode": proc.returncode, "log": str(log)})
        if proc.returncode:
            break
    summary = {
        "passed": len(results) == len(commands) and all(r["returncode"] == 0 for r in results),
        "workspace": str(dest),
        "copied_files": copied,
        "credentials_removed": True,
        "uv_offline": True,
        "independent_site_packages": True,
        "checks": results,
    }
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    (out / "clean-environment.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
