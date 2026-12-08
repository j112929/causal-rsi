import gzip
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from urllib.request import urlopen

from causal_eval.confirmation.config import ConfirmationConfig
from causal_eval.pilot.config import digest
from causal_eval.pilot.data import LocalRetriever, build_index


def prepare(
    config: ConfirmationConfig, output: Path, old_manifest: Path, source: Path | None = None
) -> dict:
    import pyarrow.parquet as pq

    started = perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    old = json.loads(old_manifest.read_text())
    excluded = set(old["question_ids"])
    if len(excluded) != 50:
        raise ValueError("Old pilot must identify exactly 50 questions")
    url = f"https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/{config.dataset_revision}/distractor/validation-00000-of-00001.parquet"
    if source is None:
        source = output / "source.parquet"
        if not source.exists():
            with urlopen(url, timeout=120) as response:
                source.write_bytes(response.read())
    if sha256(source.read_bytes()).hexdigest() != config.dataset_sha256:
        raise ValueError("Pinned dataset SHA256 mismatch")
    rows = pq.read_table(source).to_pylist()
    docs = {}
    # Freeze the corpus from ALL validation contexts, not outcome-selected questions.
    for row in rows:
        for title, sentences in zip(
            row["context"]["title"], row["context"]["sentences"], strict=True
        ):
            doc = {"title": title, "sentences": sentences}
            docs[digest(doc)] = doc
    corpus = [{"id": key, **docs[key]} for key in sorted(docs)]
    eligible = [row for row in rows if row["id"] not in excluded]
    eligible.sort(key=lambda row: sha256(f"{config.seed}:{row['id']}".encode()).hexdigest())
    selected = eligible[: config.questions]
    if len(selected) != config.questions:
        raise ValueError("Insufficient unseen-from-pilot questions")
    groups = {
        "smoke": [r["id"] for r in selected[:2]],
        "cost": [r["id"] for r in selected[2:42]],
        "confirmation": [r["id"] for r in selected[42:]],
    }
    index = build_index(corpus)
    files = {"questions.json": selected, "corpus.json.gz": corpus, "index.json.gz": index}
    hashes = {}
    sizes = {}
    for name, value in files.items():
        body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        sizes[name] = len(body)
        if name.endswith(".gz"):
            with (
                (output / name).open("wb") as file,
                gzip.GzipFile(fileobj=file, mode="wb", mtime=0, filename="") as z,
            ):
                z.write(body)
        else:
            (output / name).write_bytes(body)
        hashes[name] = sha256((output / name).read_bytes()).hexdigest()
    manifest = {
        "dataset": "hotpotqa/hotpot_qa",
        "revision": config.dataset_revision,
        "source_sha256": config.dataset_sha256,
        "seed": config.seed,
        "source_url": url,
        "license": "CC-BY-SA-4.0",
        "attribution": "Yang et al. (2018), Wikipedia contributors",
        "selection": "Exclude original 50 IDs; ascending SHA256(seed:id); disjoint 2/40/600 slices; no outcome filtering",
        "question_ids": [r["id"] for r in selected],
        "cohorts": groups,
        "excluded_pilot_ids": sorted(excluded),
        "exclusion_manifest_hash": sha256(old_manifest.read_bytes()).hexdigest(),
        "documents": len(corpus),
        "corpus_scope": "deduplicated contexts of ALL 7405 validation questions, frozen independently of cohort selection",
        "setting_change": "Larger corpus than pilot v1; no direct transfer of variance/cost guarantee",
        "heldout_scope": "Held out from our pilot only; no claim of absence from model training",
        "files": hashes,
        "uncompressed_bytes": sum(sizes.values()),
    }
    (output / "preparation-metrics.json").write_text(
        json.dumps(
            {
                "seconds": perf_counter() - started,
                "uncompressed_bytes": sum(sizes.values()),
                "shared_setup": True,
            },
            indent=2,
        )
    )
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def load_data(directory: Path) -> tuple[list[dict], LocalRetriever, dict]:
    manifest = json.loads((directory / "manifest.json").read_text())
    values = {}
    for name, expected in manifest["files"].items():
        body = (directory / name).read_bytes()
        if sha256(body).hexdigest() != expected:
            raise ValueError("Data integrity failure: " + name)
        values[name] = json.loads(gzip.decompress(body) if name.endswith(".gz") else body)
    ids = set(manifest["question_ids"])
    groups = manifest["cohorts"]
    if ids & set(manifest["excluded_pilot_ids"]) or len(ids) != 642:
        raise ValueError("Pilot overlap or wrong sample size")
    combined = [qid for group in groups.values() for qid in group]
    if len(combined) != len(set(combined)) or set(combined) != ids:
        raise ValueError("Cohorts overlap or do not partition selected questions")
    return (
        values["questions.json"],
        LocalRetriever(values["corpus.json.gz"], values["index.json.gz"]),
        manifest,
    )
