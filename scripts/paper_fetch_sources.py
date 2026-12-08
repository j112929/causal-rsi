"""Download only checksum-pinned public data, never model APIs."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--hotpot-output",
        type=Path,
        default=Path("artifacts/paper-study-v1/sources/hotpot.parquet"),
    )
    p.add_argument("--build-shared-assets", action="store_true")
    a = p.parse_args()
    meta = json.loads(Path("data/paper-study-v1/manifest.json").read_text())
    old = json.loads(Path("data/confirmation-v2/manifest.json").read_text())
    dest = Path("artifacts/paper-study-v1/sources")
    dest.mkdir(parents=True, exist_ok=True)
    items = [
        (old["source_url"], a.hotpot_output, meta["qa_source_sha256"]),
        (
            meta["numeric_source"]["dataset_url"],
            dest / "gsm8k-test.jsonl",
            meta["numeric_source"]["source_sha256"],
        ),
    ]
    for url, path, expected in items:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with urlopen(url, timeout=120) as r:
                body = r.read()
            if hashlib.sha256(body).hexdigest() != expected:
                raise ValueError("Downloaded data checksum mismatch")
            path.write_bytes(body)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Cached data checksum mismatch")
    (dest / "gsm8k-source.json").write_text(json.dumps(meta["numeric_source"], indent=2))
    if a.build_shared_assets:
        from causal_eval.confirmation.config import ConfirmationConfig
        from causal_eval.confirmation.data import prepare as prepare_shared

        targets = ["corpus.json.gz", "index.json.gz"]
        shared = Path("data/confirmation-v2")
        if not all((shared / name).exists() for name in targets):
            built = Path("artifacts/paper-study-v1/rebuilt-shared")
            prepare_shared(
                ConfirmationConfig(), built, Path("data/pilot-v1/manifest.json"), a.hotpot_output
            )
            for name in targets:
                body = (built / name).read_bytes()
                if hashlib.sha256(body).hexdigest() != old["files"][name]:
                    raise ValueError("Shared asset rebuild differs from frozen manifest")
                target = shared / name
                if target.exists() and target.read_bytes() != body:
                    raise ValueError("Refusing to overwrite a different shared asset")
                if not target.exists():
                    target.write_bytes(body)
        for name in targets:
            if hashlib.sha256((shared / name).read_bytes()).hexdigest() != old["files"][name]:
                raise ValueError("Cached shared asset mismatch")
    print("Pinned public data ready; model calls: 0; old manifests/results untouched")


if __name__ == "__main__":
    main()
