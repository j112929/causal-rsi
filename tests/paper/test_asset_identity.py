import gzip
import json
from hashlib import sha256

import pytest
from paper_research import assets
from paper_research.runner import identity, run

from causal_eval.pilot.agent import FixedAgent
from causal_eval.pilot.config import PilotConfig, digest
from causal_eval.pilot.data import build_index
from causal_eval.pilot.ledger import Ledger
from causal_eval.pilot.model import OfflineModel
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.recorder import TraceRecorder
from causal_eval.trace.store import TraceStore


def pin(base, lock):
    manifest = {
        "files": {
            name: sha256((base / name).read_bytes()).hexdigest()
            for name in ["questions.json", "corpus.json.gz", "index.json.gz"]
        }
    }
    (base / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))
    lock.write_text(
        json.dumps(
            {
                "version": "unit-qa-assets",
                "manifest_sha256": sha256((base / "manifest.json").read_bytes()).hexdigest(),
                "files": manifest["files"],
            },
            sort_keys=True,
        )
    )


@pytest.fixture
def tiny_assets(tmp_path, monkeypatch):
    base = tmp_path / "assets"
    base.mkdir()
    lock = tmp_path / "qa-lock.json"
    docs = [
        {"id": "d1", "title": "Doc A", "sentences": ["First public evidence."]},
        {"id": "d2", "title": "Doc B", "sentences": ["Second public evidence."]},
    ]
    (base / "questions.json").write_text("[]")
    (base / "corpus.json.gz").write_bytes(gzip.compress(json.dumps(docs).encode(), mtime=0))
    (base / "index.json.gz").write_bytes(
        gzip.compress(json.dumps(build_index(docs)).encode(), mtime=0)
    )
    pin(base, lock)
    monkeypatch.setattr(assets, "ASSET_DIR", base)
    monkeypatch.setattr(assets, "LOCK_FILE", lock)
    return base, lock


def coordinated_change(base):
    docs = json.loads(gzip.decompress((base / "corpus.json.gz").read_bytes()))
    docs[0]["sentences"] = ["Changed public evidence."]
    (base / "corpus.json.gz").write_bytes(gzip.compress(json.dumps(docs).encode(), mtime=0))
    (base / "index.json.gz").write_bytes(
        gzip.compress(json.dumps(build_index(docs)).encode(), mtime=0)
    )
    manifest = json.loads((base / "manifest.json").read_text())
    for name in manifest["files"]:
        manifest["files"][name] = sha256((base / name).read_bytes()).hexdigest()
    (base / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))


def test_coordinated_corpus_and_manifest_change_rejected(tiny_assets):
    base, _ = tiny_assets
    identity("qa")
    coordinated_change(base)
    with pytest.raises(assets.AssetMismatch, match="new version"):
        identity("qa")


def test_index_only_change_rejected(tiny_assets):
    base, _ = tiny_assets
    data = json.loads(gzip.decompress((base / "index.json.gz").read_bytes()))
    data["lengths"][0] += 1
    (base / "index.json.gz").write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    with pytest.raises(assets.AssetMismatch):
        identity("qa")


def test_exact_loaded_buffers_bound_to_expected_identity(tiny_assets):
    base, lock = tiny_assets
    old = assets.identity()
    coordinated_change(base)
    pin(base, lock)
    with pytest.raises(assets.AssetMismatch):
        assets.load(old)
    assert assets.load(assets.identity()).corpus[0]["sentences"] == ["Changed public evidence."]


def test_old_proof_rejected_before_client_creation(tiny_assets, tmp_path, monkeypatch):
    base, lock = tiny_assets
    old = identity("qa")
    proof = tmp_path / "proof.json"
    proof.write_text(json.dumps({"passed": True, "identities": {"qa": old}}))
    coordinated_change(base)
    pin(base, lock)

    def forbidden(*args, **kwargs):
        raise AssertionError("No API client may be created")

    monkeypatch.setattr("paper_research.runner.OpenAIModel", forbidden)
    with pytest.raises(PermissionError, match="proof"):
        run("qa", "smoke", tmp_path / "real", backend="real", approved=True, budget=1, proof=proof)


def test_v1_proof_cannot_unlock_new_identity(tiny_assets, tmp_path):
    p = tmp_path / "old.json"
    p.write_text(json.dumps({"passed": True, "identity": identity("qa")}))
    with pytest.raises(PermissionError):
        run("qa", "smoke", tmp_path / "real", backend="real", approved=True, budget=1, proof=p)


def test_asset_unchanged_dedup_then_drift_and_repin_cannot_resume(tiny_assets, tmp_path):
    base, lock = tiny_assets
    out = tmp_path / "qa"
    a = run("qa", "smoke", out)
    b = run("qa", "smoke", out)
    assert (
        a["complete_panel"]
        and b["calls"] == 0
        and b["model_events_fixture_only"] == a["model_events_fixture_only"] == 28
    )
    manifest_before = (out / "raw/manifest.json").read_bytes()
    coordinated_change(base)
    with pytest.raises(assets.AssetMismatch):
        run("qa", "smoke", out)
    pin(base, lock)
    with pytest.raises(ValueError, match="new output"):
        run("qa", "smoke", out)
    assert (out / "raw/manifest.json").read_bytes() == manifest_before


def test_old_snapshot_versions_reject_new_asset_identity(tiny_assets, tmp_path):
    base, lock = tiny_assets
    old = identity("qa")
    ledger = Ledger(tmp_path / "l.sqlite", {"unit": 1}, 1)
    store = SnapshotStore(tmp_path / "snap")
    agent = FixedAgent(
        PilotConfig(),
        assets.load(old["retrieval_assets"]),
        OfflineModel(),
        ledger,
        store,
        TraceRecorder(TraceStore(tmp_path / "t.sqlite")),
        {"study": digest(old), "retrieval_assets": old["retrieval_assets"]},
    )
    state = agent.advance(
        agent.initial({"id": "q", "question": "public evidence"}, 1), "prefix", stop=3
    )
    ref = agent.capture(state, "after_read", "prefix")
    coordinated_change(base)
    pin(base, lock)
    new = identity("qa")
    agent.versions = {"study": digest(new), "retrieval_assets": new["retrieval_assets"]}
    with pytest.raises(ValueError, match="version/provenance"):
        agent.restore(ref, "branch", "after_read")


def test_numeric_does_not_need_qa_asset_files(tiny_assets, tmp_path):
    base, lock = tiny_assets
    before = identity("numeric")
    (base / "manifest.json").unlink()
    lock.unlink()
    assert identity("numeric") == before and "retrieval_assets" not in before
    result = run("numeric", "smoke", tmp_path / "numeric")
    assert result["complete_panel"] and result["calls"] == 0
