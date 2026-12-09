"""Append-only review packets. Inputs and rubric must come from verified assets."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def export(rows, rubric, output, seed, positive_limit, expected_rejected):
    """rows: question_id, question, answer, references, em; no labels exported."""
    if not rubric.strip() or positive_limit < 0:
        raise ValueError("Rubric and nonnegative positive sample limit required")
    unique = {}
    for row in rows:
        if type(row["em"]) is not bool:
            raise ValueError("em must be boolean")
        public = {k: row[k] for k in ["question", "answer", "references"]}
        if not all(public[k] for k in public):
            raise ValueError("Question, answer and fixed references required")
        key = digest([row["question_id"], row["answer"]])
        if key in unique and unique[key] != row:
            # Different arm/run metadata is allowed, different review content is not.
            prior = unique[key]
            if any(prior[k] != row[k] for k in ["question", "references", "em"]):
                raise ValueError("Inconsistent duplicate question-answer content")
        unique[key] = row
    rejected = [k for k, r in unique.items() if not r["em"]]
    positive = sorted(
        (k for k, r in unique.items() if r["em"]), key=lambda k: digest([seed, "positive", k])
    )[:positive_limit]
    if len(rejected) != expected_rejected:
        raise ValueError("Rejected combination count differs from declared source")
    selected = rejected + positive
    root = Path(output)
    if root.exists():
        raise FileExistsError("New output directory required")
    root.mkdir(parents=True)
    mapping = {}
    items = []
    for key in selected:
        row = unique[key]
        item_id = digest([seed, "blind-item", key])
        mapping[item_id] = {
            "question_id": row["question_id"],
            "answer": row["answer"],
            "em": row["em"],
            "source_key": key,
        }
        items.append(
            {"item_id": item_id, **{k: row[k] for k in ["question", "answer", "references"]}}
        )
    packet_identity = digest({"items": sorted(items, key=lambda r: r["item_id"]), "rubric": rubric})
    for reviewer in ["reviewer1", "reviewer2"]:
        ordered = sorted(items, key=lambda r: digest([seed, reviewer, r["item_id"]]))
        write_new(
            root / reviewer / "packet.json",
            {"packet_identity": packet_identity, "rubric": rubric, "items": ordered},
        )
        write_new(
            root / reviewer / "responses-template.json",
            {
                "packet_identity": packet_identity,
                "reviewer_id": "",
                "attestation": "",
                "judgments": [],
            },
        )
    write_new(root / "private" / "mapping.json", mapping)
    manifest = {
        "packet_identity": packet_identity,
        "source_digest": digest(rows),
        "rubric_digest": digest(rubric),
        "seed": seed,
        "rejected_combinations": len(rejected),
        "positive_sample": len(positive),
        "positive_population": sum(r["em"] for r in unique.values()),
        "sampling_scope": "Unique question-answer pairs in supplied source only; positives are a sample",
        "status": "WAITING_FOR_INDEPENDENT_HUMANS",
        "real_calls": 0,
    }
    write_new(root / "private" / "manifest.json", manifest)
    return manifest


def load_response(root, path):
    root = Path(root)
    data = json.loads(Path(path).read_text())
    manifest = json.loads((root / "private/manifest.json").read_text())
    mapping = json.loads((root / "private/mapping.json").read_text())
    if data["packet_identity"] != manifest["packet_identity"]:
        raise ValueError("Packet identity mismatch")
    if (
        not data.get("reviewer_id", "").strip()
        or data.get("attestation") != "independent_human_review"
    ):
        raise ValueError("Named independent human attestation required; software cannot verify it")
    seen = set()
    for judgment in data["judgments"]:
        if judgment["item_id"] not in mapping or judgment["item_id"] in seen:
            raise ValueError("Unknown or duplicate item")
        if judgment["label"] not in ["correct", "incorrect", "unresolved"]:
            raise ValueError("Unknown label")
        if not judgment.get("reason", "").strip() or not judgment.get("category", "").strip():
            raise ValueError("Reason and disagreement category required")
        seen.add(judgment["item_id"])
    return data


def ingest(root, slot, path):
    if slot not in ["reviewer1", "reviewer2", "adjudicator"]:
        raise ValueError("Invalid review role")
    root = Path(root)
    data = load_response(root, path)
    for other in ["reviewer1", "reviewer2", "adjudicator"]:
        p = root / "private" / (other + ".json")
        if p.exists() and json.loads(p.read_text())["reviewer_id"] == data["reviewer_id"]:
            raise ValueError("Distinct reviewers required")
    write_new(root / "private" / (slot + ".json"), data)
    return summarize(root)


def summarize(root):
    root = Path(root)
    mapping = json.loads((root / "private/mapping.json").read_text())
    reviews = {}
    for slot in ["reviewer1", "reviewer2", "adjudicator"]:
        p = root / "private" / (slot + ".json")
        reviews[slot] = (
            {j["item_id"]: j for j in load_response(root, p)["judgments"]} if p.exists() else {}
        )
    matched = agreed = 0
    disagreement_types = Counter()
    final = []
    for key, meta in mapping.items():
        left, right = reviews["reviewer1"].get(key), reviews["reviewer2"].get(key)
        label = "unresolved"
        state = "awaiting_two_reviews"
        if left and right:
            matched += 1
            if left["label"] == right["label"]:
                agreed += 1
                label = left["label"]
                state = "agreed"
            else:
                disagreement_types[" | ".join(sorted([left["category"], right["category"]]))] += 1
                third = reviews["adjudicator"].get(key)
                state = "adjudicated" if third else "awaiting_adjudication"
                if third:
                    label = third["label"]
        final.append(
            {"item_id": key, "question_id": meta["question_id"], "label": label, "state": state}
        )
    return {
        "items": len(mapping),
        "questions": len({m["question_id"] for m in mapping.values()}),
        "paired_reviews": matched,
        "agreement_count": agreed,
        "agreement_fraction": agreed / matched if matched else None,
        "disagreement_types": dict(disagreement_types),
        "unresolved": sum(r["label"] == "unresolved" for r in final),
        "complete_resolved": all(r["label"] != "unresolved" for r in final),
        "unit": "Question-answer pair; pairs within question are correlated; no iid CI",
        "independence": "Attestation only; personnel and blinding require external verification",
        "final_labels": final,
    }


def adjudication_queue(root, output):
    """Export disputes only; no arm, EM, previous audit or pair information."""
    root = Path(root)
    packet = json.loads((root / "reviewer1/packet.json").read_text())
    reviews = [
        load_response(root, root / "private" / (slot + ".json"))
        for slot in ["reviewer1", "reviewer2"]
    ]
    if reviews[0]["reviewer_id"] == reviews[1]["reviewer_id"]:
        raise ValueError("Distinct reviewers required")
    maps = [{r["item_id"]: r for r in review["judgments"]} for review in reviews]
    items = [
        dict(item, independent_judgments=[maps[0][item["item_id"]], maps[1][item["item_id"]]])
        for item in packet["items"]
        if all(item["item_id"] in m for m in maps)
        and maps[0][item["item_id"]]["label"] != maps[1][item["item_id"]]["label"]
    ]
    write_new(output, {**packet, "items": items})
    return {"disputes": len(items), "packet_identity": packet["packet_identity"]}
