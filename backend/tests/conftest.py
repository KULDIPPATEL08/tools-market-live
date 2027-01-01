"""ASGITransport does not run FastAPI startup. Seed only a disposable database."""
import os
import tempfile
from pathlib import Path

import pytest

_workspace = tempfile.TemporaryDirectory(prefix="scoutboard-tests-")
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_workspace.name) / "test.db").as_posix()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    from backend.app.core.database import engine
    from backend.app.init_db import init_database

    assert Path(engine.url.database).parent == Path(_workspace.name)
    init_database()
    yield
    engine.dispose()
    _workspace.cleanup()


@pytest.fixture
def source_dns(monkeypatch):
    """Only replace the two test hostname lookups when explicitly offline."""
    if os.getenv("SCOUTBOARD_TEST_OFFLINE") != "1":
        return
    import socket
    from backend.app.core import ssrf
    from types import SimpleNamespace

    def lookup(host, port):
        assert host in {"example.com", "www.technologyreview.com"}
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(ssrf, "socket", SimpleNamespace(getaddrinfo=lookup, gaierror=socket.gaierror))


@pytest.fixture
def github_repo_response(monkeypatch):
    if os.getenv("SCOUTBOARD_TEST_OFFLINE") != "1":
        return
    import httpx
    from types import SimpleNamespace
    from backend.app.services import tool_gatherer

    def respond(request):
        assert str(request.url) == "https://api.github.com/repos/vllm-project/vllm"
        return httpx.Response(200, json={
            "name": "vllm", "full_name": "vllm-project/vllm",
            "description": "Offline test record", "language": "Python",
            "html_url": "https://github.com/vllm-project/vllm",
        })

    def client(**kwargs):
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(tool_gatherer, "httpx", SimpleNamespace(AsyncClient=client))
