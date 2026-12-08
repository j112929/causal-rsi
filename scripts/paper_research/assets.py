"""Independent QA asset pin, distinct from the mutable asset manifest."""

import gzip
import json
from hashlib import sha256
from pathlib import Path

from causal_eval.pilot.data import LocalRetriever

ASSET_DIR = Path("data/confirmation-v2")
LOCK_FILE = Path("configs/paper-study-v2/qa-assets.json")
MESSAGE = "QA retrieval asset drift: reject old proof/snapshot/resume; create a new version and output directory, never overwrite old assets"


class AssetMismatch(ValueError):
    pass


def verified_bytes():
    try:
        lock_bytes = LOCK_FILE.read_bytes()
        lock = json.loads(lock_bytes)
        manifest_bytes = (ASSET_DIR / "manifest.json").read_bytes()
        if sha256(manifest_bytes).hexdigest() != lock["manifest_sha256"]:
            raise AssetMismatch(MESSAGE)
        manifest = json.loads(manifest_bytes)
        if manifest["files"] != lock["files"]:
            raise AssetMismatch(MESSAGE)
        values = {}
        for name, expected in lock["files"].items():
            if Path(name).name != name:
                raise AssetMismatch(MESSAGE)
            body = (ASSET_DIR / name).read_bytes()
            if sha256(body).hexdigest() != expected:
                raise AssetMismatch(MESSAGE)
            values[name] = body
        result = {
            "lock_version": lock["version"],
            "lock_sha256": sha256(lock_bytes).hexdigest(),
            "manifest_sha256": sha256(manifest_bytes).hexdigest(),
            "files": dict(lock["files"]),
        }
        return result, values
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise AssetMismatch(MESSAGE) from exc


def identity():
    return verified_bytes()[0]


def load(expected):
    # Construct from these exact verified byte buffers, not a second unbound disk load.
    actual, values = verified_bytes()
    if actual != expected:
        raise AssetMismatch(MESSAGE)
    corpus = json.loads(gzip.decompress(values["corpus.json.gz"]))
    index = json.loads(gzip.decompress(values["index.json.gz"]))
    return LocalRetriever(corpus, index)
