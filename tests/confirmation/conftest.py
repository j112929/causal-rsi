import gzip
import json
import socket
from hashlib import sha256
from pathlib import Path

import pytest

pytest.importorskip("tiktoken")
from causal_eval.confirmation.config import ConfirmationConfig
from causal_eval.confirmation.runner import ConfirmationRunner


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("No network in confirmation tests")

    monkeypatch.setattr(socket.socket, "connect", fail)


@pytest.fixture
def study(tmp_path):
    root = Path(__file__).resolve().parents[2]
    source = root / "data/confirmation-v2"
    destination = tmp_path / "data"
    destination.mkdir()
    manifest = json.loads((source / "manifest.json").read_text())
    # Public selected IDs/gold, but a deliberately tiny TEST corpus for fast software checks.
    questions = json.loads((source / "questions.json").read_text())
    corpus = json.loads((root / "data/pilot-v1/corpus.json").read_text())
    index = json.loads((root / "data/pilot-v1/index.json").read_text())
    files = {
        "questions.json": json.dumps(questions).encode(),
        "corpus.json.gz": gzip.compress(json.dumps(corpus).encode()),
        "index.json.gz": gzip.compress(json.dumps(index).encode()),
    }
    for name, body in files.items():
        (destination / name).write_bytes(body)
    manifest["files"] = {name: sha256(body).hexdigest() for name, body in files.items()}
    manifest["corpus_scope"] = "TEST FIXTURE: small corpus, not real-study evidence"
    (destination / "manifest.json").write_text(json.dumps(manifest))
    runner = ConfirmationRunner(ConfirmationConfig(), destination, tmp_path / "study")
    try:
        yield runner
    finally:
        runner.close()
