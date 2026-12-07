from typing import Protocol


class ExperimentEvidenceReader(Protocol):
    """Read-only boundary for a future hypothesis/proposal/validation controller."""

    def export_evidence(self, experiment_id: str) -> str:
        """Return an immutable JSON string containing persisted evidence and provenance."""
        ...
