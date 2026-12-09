import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from answer_review.workflow import export, ingest, summarize


def source():
    return [
        {
            "question_id": f"q{i // 2}",
            "question": f"Question {i // 2}",
            "answer": f"answer {i}",
            "references": ["Fixed cited reference"],
            "em": i >= 3,
            "arm": "SECRET",
            "audit": "OLD_LABEL",
        }
        for i in range(6)
    ]


def packet(tmp_path):
    root = tmp_path / "review"
    export(source(), "Fixture rubric only", root, "frozen-seed", 2, 3)
    return root


def response(root, tmp_path, reviewer, label="correct"):
    p = json.loads((root / "reviewer1/packet.json").read_text())
    data = {
        "packet_identity": p["packet_identity"],
        "reviewer_id": reviewer,
        "attestation": "independent_human_review",
        "judgments": [
            {"item_id": r["item_id"], "label": label, "reason": "Fixture only", "category": "alias"}
            for r in p["items"]
        ],
    }
    path = tmp_path / (reviewer + ".json")
    path.write_text(json.dumps(data))
    return path


def test_blind_and_sampling(tmp_path):
    root = packet(tmp_path)
    p = (root / "reviewer1/packet.json").read_text()
    assert all(x not in p for x in ["SECRET", "OLD_LABEL", "question_id", '"em"', "source_key"])
    assert len(json.loads(p)["items"]) == 5
    assert summarize(root)["agreement_fraction"] is None
    assert not summarize(root)["complete_resolved"]
    with pytest.raises(FileExistsError):
        export(source(), "Fixture rubric only", root, "frozen-seed", 2, 3)
    other = tmp_path / "other"
    export(source(), "Fixture rubric only", other, "frozen-seed", 2, 3)
    assert (root / "reviewer1/packet.json").read_bytes() == (
        other / "reviewer1/packet.json"
    ).read_bytes()


def test_import_adjudication_and_no_overwrite(tmp_path):
    root = packet(tmp_path)
    first = response(root, tmp_path, "one")
    ingest(root, "reviewer1", first)
    with pytest.raises(ValueError):
        ingest(root, "reviewer2", first)
    with pytest.raises(FileExistsError):
        ingest(root, "reviewer1", response(root, tmp_path, "replacement"))
    result = ingest(root, "reviewer2", response(root, tmp_path, "two", "incorrect"))
    assert result["agreement_fraction"] == 0 and result["unresolved"] == 5
    assert result["questions"] == 3
    result = ingest(root, "adjudicator", response(root, tmp_path, "three"))
    assert result["complete_resolved"]
    assert result["agreement_fraction"] == 0  # Third opinion does not overwrite agreement.


def test_tamper_duplicate_missing_reason(tmp_path):
    root = packet(tmp_path)
    path = response(root, tmp_path, "one")
    data = json.loads(path.read_text())
    for mutation in ["hash", "duplicate", "reason"]:
        changed = json.loads(json.dumps(data))
        if mutation == "hash":
            changed["packet_identity"] = "wrong"
        elif mutation == "duplicate":
            changed["judgments"].append(changed["judgments"][0])
        else:
            changed["judgments"][0]["reason"] = ""
        path.write_text(json.dumps(changed))
        with pytest.raises(ValueError):
            ingest(root, "reviewer1", path)


def test_source_count_conflict(tmp_path):
    with pytest.raises(ValueError):
        export(source(), "rubric", tmp_path / "bad", "seed", 1, 144)
    rows = source()
    rows.append({**rows[0], "em": True})
    with pytest.raises(ValueError):
        export(rows, "rubric", tmp_path / "conflict", "seed", 1, 3)


def test_disputes_queue_is_blind(tmp_path):
    from answer_review.workflow import adjudication_queue

    root = packet(tmp_path)
    ingest(root, "reviewer1", response(root, tmp_path, "one"))
    ingest(root, "reviewer2", response(root, tmp_path, "two", "incorrect"))
    destination = tmp_path / "third.json"
    assert adjudication_queue(root, destination)["disputes"] == 5
    text = destination.read_text()
    assert all(word not in text for word in ["SECRET", "OLD_LABEL", "question_id", '"em"'])
