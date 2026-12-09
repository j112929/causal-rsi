"""API-free review transport. Never creates ratings."""

import argparse
import json
from pathlib import Path

from answer_review.workflow import adjudication_queue, export, ingest, summarize


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("--output", type=Path, required=True)
    s = p.add_subparsers(dest="command", required=True)
    e = s.add_parser("export")
    e.add_argument("--source", type=Path, required=True)
    e.add_argument("--rubric", type=Path, required=True)
    e.add_argument("--seed", required=True)
    e.add_argument("--positive-limit", type=int, required=True)
    e.add_argument("--expected-rejected", type=int, required=True)
    i = s.add_parser("import")
    i.add_argument("--slot", choices=["reviewer1", "reviewer2", "adjudicator"], required=True)
    i.add_argument("--responses", type=Path, required=True)
    q = s.add_parser("adjudication-queue")
    q.add_argument("--destination", type=Path, required=True)
    s.add_parser("summary")
    a = p.parse_args()
    if a.command == "export":
        result = export(
            json.loads(a.source.read_text()),
            a.rubric.read_text(),
            a.output,
            a.seed,
            a.positive_limit,
            a.expected_rejected,
        )
    elif a.command == "import":
        result = ingest(a.output, a.slot, a.responses)
    elif a.command == "adjudication-queue":
        result = adjudication_queue(a.output, a.destination)
    else:
        result = summarize(a.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
