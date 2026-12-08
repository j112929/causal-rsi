"""Measure one shared QA-index rebuild, or reuse the same saved measurement."""

import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter

from causal_eval.pilot.config import digest
from causal_eval.pilot.data import build_index

p = argparse.ArgumentParser()
p.add_argument(
    "--output", type=Path, default=Path("artifacts/paper-study-v1-audited/shared-setup.json")
)
a = p.parse_args()
if a.output.exists():
    print("Preserved existing shared-setup measurement:", a.output)
else:
    corpus = json.loads(gzip.decompress(Path("data/confirmation-v2/corpus.json.gz").read_bytes()))
    expected = json.loads(gzip.decompress(Path("data/confirmation-v2/index.json.gz").read_bytes()))
    began = perf_counter()
    rebuilt = build_index(corpus)
    elapsed = perf_counter() - began
    assert digest(rebuilt) == digest(expected)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(
        json.dumps(
            {
                "rebuild_seconds": elapsed,
                "documents": len(corpus),
                "identical_index": True,
                "index_digest": digest(rebuilt),
                "model_calls": 0,
                "allocation": "One observed joint-campaign rebuild; additive1/3 per method. Standalone estimates include full setup once and are reconstructed, not three observations.",
                "historical_assets": "Prior prefix/API spending remains sunk.",
            },
            indent=2,
        )
    )
    print("Shared index verified:", elapsed)
