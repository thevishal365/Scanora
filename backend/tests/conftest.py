import ipaddress
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient
from google import genai

from tests.helpers import session_headers

_offline = pytest.MonkeyPatch()
_network_guard_enabled = False


def _check_network(event, args):
    if not _network_guard_enabled:
        return
    if event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex", "socket.gethostbyaddr"}:
        host = args[0]
    elif event in {"socket.connect", "socket.sendto"}:
        address = args[1]
        if not isinstance(address, tuple):
            return  # Local Unix-domain sockets, where supported.
        host = address[0]
    else:
        return
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if host == "localhost":
        return
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local:
        raise AssertionError("Outbound network is disabled during offline tests. Mock the request.")


def _deny_provider(*args, **kwargs):
    raise AssertionError("Provider initialization is disabled during offline tests. Mock the client.")


def pytest_configure(config):
    global _network_guard_enabled
    _offline.setenv("PYTHON_DOTENV_DISABLED", "1")
    _offline.setenv("SCANORA_ENV", "development")
    _offline.setenv("SCANORA_ENABLE_LIVE_EVALUATION", "0")
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS",
                 "SCANORA_EVAL_GEMINI_API_KEY", "SCANORA_EVAL_GEMINI_MODEL"):
        _offline.delenv(name, raising=False)
    _offline.setattr(genai, "Client", _deny_provider)
    sys.addaudithook(_check_network)
    _network_guard_enabled = True


def pytest_collection_modifyitems(config, items):
    live = [item for item in items if item.get_closest_marker("integration")]
    if live:
        items[:] = [item for item in items if item not in live]
        config.hook.pytest_deselected(items=live)


def pytest_unconfigure(config):
    global _network_guard_enabled
    _network_guard_enabled = False
    _offline.undo()


@pytest.fixture
def client():
    from main import app

    with TestClient(app) as test_client:
        test_client.headers.update(session_headers(test_client))
        yield test_client


@pytest.fixture
def poll_analysis():
    def poll(client, submission):
        assert submission.status_code == 202
        task_id = submission.json()["task_id"]
        for _ in range(200):
            response = client.post("/api/analyze/status", json={"task_id": task_id})
            if response.status_code != 200 or response.json()["status"] not in {"queued", "processing"}:
                return response
            time.sleep(0.01)
        pytest.fail("Analysis task did not finish within the test timeout.")

    return poll
