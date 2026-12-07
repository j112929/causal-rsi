import hashlib
import os
import tempfile
from pathlib import Path

from causal_eval.core.exceptions import SnapshotError
from causal_eval.core.schemas import AgentSnapshot
from causal_eval.snapshot.serializer import StateSerializer


class SnapshotStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def digest(snapshot: AgentSnapshot) -> str:
        body = snapshot.model_dump(by_alias=True, exclude={"content_hash"})
        return hashlib.sha256(StateSerializer.dumps(body)).hexdigest()

    def put(self, snapshot: AgentSnapshot) -> AgentSnapshot:
        saved = snapshot.model_copy(deep=True)
        saved.content_hash = self.digest(saved)
        payload = StateSerializer.dumps(saved.model_dump(by_alias=True))
        fd, temp = tempfile.mkstemp(dir=self.path)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(payload)
            os.replace(temp, self.path / f"{saved.content_hash}.json")
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        return saved

    def get(self, content_hash: str) -> AgentSnapshot:
        if len(content_hash) != 64 or any(c not in "0123456789abcdef" for c in content_hash):
            raise SnapshotError("Invalid snapshot hash")
        snap = AgentSnapshot.model_validate(
            StateSerializer.loads((self.path / f"{content_hash}.json").read_bytes())
        )
        if (
            snap.schema_version != "1"
            or self.digest(snap) != content_hash
            or snap.content_hash != content_hash
        ):
            raise SnapshotError("Snapshot integrity or version mismatch")
        return snap
