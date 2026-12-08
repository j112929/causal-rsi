import socket
from pathlib import Path

import pytest

pytest.importorskip("tiktoken")
from causal_eval.pilot.config import PilotConfig
from causal_eval.pilot.runner import PilotRunner


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Pilot tests must not perform network requests")

    monkeypatch.setattr(socket.socket, "connect", fail)


@pytest.fixture
def pilot(tmp_path):
    data = Path(__file__).resolve().parents[2] / "data/pilot-v1"
    runner = PilotRunner(PilotConfig(), data, tmp_path / "pilot")
    try:
        yield runner
    finally:
        runner.close()
