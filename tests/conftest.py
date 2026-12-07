import pytest

from causal_eval import CausalEvaluationRuntime
from causal_eval.adapters.mock import MockAdapter
from causal_eval.snapshot.store import SnapshotStore
from causal_eval.trace.store import TraceStore


@pytest.fixture
def runtime(tmp_path):
    return CausalEvaluationRuntime(
        MockAdapter(), TraceStore(tmp_path / "meta.sqlite"), SnapshotStore(tmp_path / "snapshots")
    )
