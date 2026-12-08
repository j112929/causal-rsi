import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq


def prepare(source, out):
    source, out = Path(source), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (
        hashlib.sha256(source.read_bytes()).hexdigest()
        != "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6"
    ):
        raise ValueError("Hotpot source mismatch")
    excluded = set()
    for path in ["data/pilot-v1/manifest.json", "data/confirmation-v2/manifest.json"]:
        excluded.update(json.loads(Path(path).read_text())["question_ids"])
    rows = pq.read_table(source).to_pylist()
    rows = [r for r in rows if r["id"] not in excluded]
    rows.sort(key=lambda r: hashlib.sha256(f"48261208:{r['id']}".encode()).hexdigest())
    selected = [{k: r[k] for k in ["id", "question", "answer"]} for r in rows]
    qa = {
        "smoke": selected[:2],
        "design": selected[2:42],
        "confirmation_candidate_pool": selected[42:],
    }
    gsm_source = Path("artifacts/paper-study-v1/sources/gsm8k-test.jsonl")
    gsm_meta = json.loads(Path("artifacts/paper-study-v1/sources/gsm8k-source.json").read_text())
    if hashlib.sha256(gsm_source.read_bytes()).hexdigest() != gsm_meta["source_sha256"]:
        raise ValueError("GSM source mismatch")
    numeric = []
    for line in gsm_source.read_text().splitlines():
        r = json.loads(line)
        numeric.append(
            {
                "id": hashlib.sha256(r["question"].encode()).hexdigest(),
                "question": r["question"],
                "answer": r["answer"].rsplit("####", 1)[1].strip(),
            }
        )
    numeric.sort(key=lambda r: hashlib.sha256(("48261209:" + r["id"]).encode()).hexdigest())
    math = {
        "smoke": numeric[:2],
        "design": numeric[2:22],
        "confirmation_candidate_pool": numeric[22:],
    }
    for name, cohorts in [("qa", qa), ("numeric", math)]:
        path = out / (name + ".json")
        value = {"cohorts": cohorts}
        if path.exists() and json.loads(path.read_text()) != value:
            raise ValueError("Refusing to replace dataset")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    meta = {
        "version": "paper-study-v1",
        "selection": "SHA-ranked fixed candidate pools, no outcome selection; final N NOT frozen",
        "excluded_qa_ids": sorted(excluded),
        "qa_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "qa_license": "CC-BY-SA-4.0",
        "numeric_source": gsm_meta,
        "numeric_license": "MIT",
        "files": {
            n: hashlib.sha256((out / n).read_bytes()).hexdigest()
            for n in ["qa.json", "numeric.json"]
        },
        "cohort_sizes": {
            "qa": {k: len(v) for k, v in qa.items()},
            "numeric": {k: len(v) for k, v in math.items()},
        },
    }
    (out / "manifest.json").write_text(json.dumps(meta, indent=2))
    return meta
