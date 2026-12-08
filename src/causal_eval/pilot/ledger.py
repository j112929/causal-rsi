import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from time import time
from typing import Any

from causal_eval.pilot.config import digest


class BudgetStop(RuntimeError):
    pass


class AmbiguousCall(RuntimeError):
    pass


class Ledger:
    """Serial runner; transactional call reservations survive process loss.

    All known failures are terminal study observations, never selectively deleted.
    A budget pause can resume using only exact same-job, same-input completed calls.
    An in-flight/unknown API attempt is never automatically reissued after a crash.
    """

    def __init__(self, path: Path, manifest: dict, cap: float):
        self.path, self.manifest, self.cap = path, manifest, cap
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, payload TEXT);
                CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, status TEXT, payload TEXT);
                CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, job TEXT, kind TEXT, payload TEXT);
                CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, job TEXT, status TEXT,
                    reservation REAL, charged REAL, payload TEXT);
            """)
            previous = db.execute("SELECT payload FROM meta WHERE key='manifest'").fetchone()
            payload = json.dumps(manifest, sort_keys=True)
            if previous and previous[0] != payload:
                raise ValueError("Run manifest changed; use a new output directory")
            db.execute("INSERT OR IGNORE INTO meta VALUES ('manifest',?)", (payload,))

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def meta(self, key: str, value: Any = None) -> Any:
        with self.db() as db:
            if value is not None:
                db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, json.dumps(value)))
                return value
            row = db.execute("SELECT payload FROM meta WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def job(self, job_id: str) -> dict | None:
        with self.db() as db:
            row = db.execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_job(self, record: dict) -> None:
        with self.db() as db:
            db.execute(
                "INSERT OR REPLACE INTO jobs VALUES (?,?,?)",
                (record["run_id"], record["status"], json.dumps(record)),
            )

    def jobs(self, stage: str | None = None) -> list[dict]:
        with self.db() as db:
            result = [json.loads(r[0]) for r in db.execute("SELECT payload FROM jobs ORDER BY id")]
        return [r for r in result if stage is None or r["stage"] == stage]

    def event(self, job_id: str, kind: str, **payload: Any) -> None:
        with self.db() as db:
            db.execute(
                "INSERT INTO events(job,kind,payload) VALUES (?,?,?)",
                (job_id, kind, json.dumps({"time": time(), **payload})),
            )

    def events(self, job_id: str | None = None) -> list[dict]:
        with self.db() as db:
            rows = db.execute(
                "SELECT job,kind,payload FROM events"
                + (" WHERE job=?" if job_id else "")
                + " ORDER BY id",
                (job_id,) if job_id else (),
            )
            return [{"job": r[0], "kind": r[1], **json.loads(r[2])} for r in rows]

    def call(self, call_id: str) -> dict | None:
        with self.db() as db:
            row = db.execute("SELECT status,payload FROM calls WHERE id=?", (call_id,)).fetchone()
            return {"status": row[0], **json.loads(row[1])} if row else None

    def calls(self) -> list[dict]:
        with self.db() as db:
            return [
                {
                    "call_id": r[0],
                    "job": r[1],
                    "status": r[2],
                    "reservation_usd": r[3],
                    "charged_estimate_usd": r[4],
                    **json.loads(r[5]),
                }
                for r in db.execute("SELECT * FROM calls ORDER BY rowid")
            ]

    def reserve(self, key: str, job_id: str, amount: float, payload: dict) -> dict | None:
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT status,payload FROM calls WHERE id=?", (key,)).fetchone()
            if old:
                if old[0] == "complete":
                    return json.loads(old[1])
                raise AmbiguousCall("An existing attempt is not reusable; inspect recorded status")
            spent = db.execute("SELECT COALESCE(SUM(charged),0) FROM calls").fetchone()[0]
            if spent + amount > self.cap:
                raise BudgetStop("Estimated/reserved budget exhausted before API request")
            db.execute(
                "INSERT INTO calls VALUES (?,?,?,?,?,?)",
                (key, job_id, "reserved", amount, amount, json.dumps(payload)),
            )
        return None

    def finish_call(self, key: str, status: str, cost: float, payload: dict) -> None:
        with self.db() as db:
            db.execute(
                "UPDATE calls SET status=?,charged=?,payload=? WHERE id=?",
                (status, cost, json.dumps(payload), key),
            )

    def export(self, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        for name, rows in [
            ("runs", self.jobs()),
            ("events", self.events()),
            ("calls", self.calls()),
        ]:
            (destination / f"{name}.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            )
        with self.db() as db:
            checks = {
                key: json.loads(payload)
                for key, payload in db.execute("SELECT key,payload FROM meta WHERE key!='manifest'")
            }
        (destination / "checks.json").write_text(json.dumps(checks, indent=2))
        (destination / "manifest.json").write_text(json.dumps(self.manifest, indent=2))


def job_key(identity: dict) -> str:
    return digest(identity)


class RecordedLedger:
    """Read-only analysis view reconstructed solely from exported records."""

    def __init__(self, directory: Path):
        self.manifest = json.loads((directory / "manifest.json").read_text())
        self._jobs = [
            json.loads(line) for line in (directory / "runs.jsonl").read_text().splitlines()
        ]
        self._calls = [
            json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()
        ]
        self._events = [
            json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()
        ]
        self._meta = json.loads((directory / "checks.json").read_text())

    def jobs(self, stage: str | None = None) -> list[dict]:
        return [r for r in self._jobs if stage is None or r["stage"] == stage]

    def calls(self) -> list[dict]:
        return self._calls

    def events(self, job_id: str | None = None) -> list[dict]:
        return [r for r in self._events if job_id is None or r["job"] == job_id]

    def meta(self, key: str) -> Any:
        return self._meta.get(key)
