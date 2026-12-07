import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from causal_eval.core.schemas import TraceEvent


class TraceStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, run TEXT, payload TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS documents (id TEXT, kind TEXT, payload TEXT, PRIMARY KEY (id,kind))"
            )

            # Migrate the development schema without discarding persisted evidence.
            columns = db.execute("PRAGMA table_info(documents)").fetchall()
            if not any(col[1] == "kind" and col[5] for col in columns):
                db.execute("ALTER TABLE documents RENAME TO documents_v0")
                db.execute(
                    "CREATE TABLE documents (id TEXT, kind TEXT, payload TEXT, PRIMARY KEY (id,kind))"
                )
                db.execute("INSERT INTO documents SELECT id,kind,payload FROM documents_v0")
                db.execute("DROP TABLE documents_v0")
            db.execute("CREATE INDEX IF NOT EXISTS events_by_run ON events(run)")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def append(self, event: TraceEvent) -> None:
        with self._lock, self.connect() as db:
            db.execute(
                "INSERT INTO events VALUES (?,?,?)",
                (event.event_id, event.run_id, event.model_dump_json()),
            )

    def events(self, run_id: str) -> list[TraceEvent]:
        with self.connect() as db:
            return [
                TraceEvent.model_validate_json(row[0])
                for row in db.execute(
                    "SELECT payload FROM events WHERE run=? ORDER BY rowid", (run_id,)
                )
            ]

    def save(self, key: str, kind: str, payload: str) -> None:
        with self._lock, self.connect() as db:
            db.execute("INSERT OR REPLACE INTO documents VALUES (?,?,?)", (key, kind, payload))

    def load(self, key: str, kind: str) -> str:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload FROM documents WHERE id=? AND kind=?", (key, kind)
            ).fetchone()
        if row is None:
            raise KeyError(key)
        return str(row[0])

    def export_jsonl(self, run_id: str, path: str | Path) -> None:
        Path(path).write_text("".join(e.model_dump_json() + "\n" for e in self.events(run_id)))
