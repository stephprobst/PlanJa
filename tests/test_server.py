import socket
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread

import httpx
import pytest
import uvicorn

from planja.model import initialize
from planja.server import HOST, WATCHED, Project, create_app


@pytest.fixture
def client(tmp_path: Path) -> Generator[httpx.Client]:
    """Exercise Uvicorn directly so tests can consume the event stream."""
    initialize(tmp_path)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
        url = f"http://{HOST}:{port}"
        app = create_app(tmp_path, port, closing=lambda: server.should_exit)
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.01)
            with httpx.Client(base_url=url, trust_env=False) as session:
                yield session
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def test_server_boundaries(client: httpx.Client, tmp_path: Path) -> None:
    for headers in [{"Origin": "null"}, {"Host": "unexpected.example"}]:
        assert client.get("/api/snapshot", headers=headers).status_code == 403
    for url in ["/project.yaml", "/api/config", "/%2e%2e/project.yaml"]:
        assert client.get(url).status_code == 404

    revision = client.get("/api/snapshot").json()["revision"]
    assert client.put("/api/layout", json={}).status_code == 403
    client.headers["origin"] = str(client.base_url).rstrip("/")
    for positions in [
        {"API": [False, 1]},
        {"unknown": [0, 0]},
        {"API": ["4", 2]},
        {"API": [1]},
        {"api": [0, 0], "API": [0, 0]},
    ]:
        response = client.put(
            "/api/layout", json={"revision": revision, "positions": positions}
        )
        assert response.status_code == 422
    response = client.put(
        "/api/layout",
        content='{"positions":{"API":[NaN,0]},"revision":"test"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert not (tmp_path / "layout.yaml").exists()


def test_racing_saves(client: httpx.Client, tmp_path: Path) -> None:
    client.headers["origin"] = str(client.base_url).rstrip("/")
    revision = client.get("/api/snapshot").json()["revision"]
    before = (tmp_path / "project.yaml").read_bytes()

    def move(x: int) -> int:
        response = client.put(
            "/api/layout", json={"revision": revision, "positions": {"api": [x, 0]}}
        )
        return response.status_code

    with ThreadPoolExecutor(2) as pool:
        status = list(pool.map(move, [10, 20]))
    assert sorted(status) == [200, 409]
    latest = client.get("/api/snapshot").json()
    assert latest["layout"] == {"API": [[10, 20][status.index(200)], 0]}
    assert latest["revision"] != revision
    assert before == (tmp_path / "project.yaml").read_bytes()


def test_live_reload_and_recovery(client: httpx.Client, tmp_path: Path) -> None:
    path = tmp_path / "project.yaml"
    text = path.read_text()
    with client.stream("GET", "/api/events") as stream:
        events = (line for line in stream.iter_lines() if line.startswith("data:"))
        original = client.get("/api/snapshot").json()
        path.write_text("Test: [")
        assert next(events)
        invalid = client.get("/api/snapshot").json()
        assert invalid["cards"] == original["cards"]
        assert invalid["diagnostics"][0]["file"] == "project.yaml"
        new = tmp_path / "new.yaml"
        new.write_text(text.replace("Verify:", "Check:"))
        new.replace(path)
        assert next(events)
        valid = client.get("/api/snapshot").json()
        assert valid["cards"][-1]["id"] == "Check"
        assert not valid["diagnostics"]
        assert '"Check"' in (tmp_path / "project.schema.json").read_text()
        (tmp_path / "layout.yaml").write_text("API: [2,3]")
        assert next(events)
        assert client.get("/api/snapshot").json()["layout"] == {"API": [2, 3]}


def test_broken_layout_does_not_hide_plan(tmp_path: Path) -> None:
    state = Project(tmp_path)
    state.refresh(WATCHED)
    assert state.snapshot()["config"] is None
    assert state.snapshot()["diagnostics"]
    initialize(tmp_path)
    (tmp_path / "layout.yaml").write_text("api: [20, 40]")
    state.refresh(WATCHED)
    assert state.snapshot()["layout"] == {"API": (20, 40)}
    (tmp_path / "layout.yaml").write_text("api: [")
    state.refresh(WATCHED)
    broken = state.snapshot()
    assert not broken["layoutValid"]
    assert broken["layout"] == {"API": (20, 40)}
    assert len(broken["cards"]) == 6


def test_failed_replace_reports_error_and_keeps_layout(
    client: httpx.Client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.headers["origin"] = str(client.base_url).rstrip("/")
    revision = client.get("/api/snapshot").json()["revision"]
    saved = client.put(
        "/api/layout", json={"revision": revision, "positions": {"API": [20, 40]}}
    )
    revision = saved.json()["revision"]
    path = tmp_path / "layout.yaml"
    before = path.read_bytes()

    def deny_replace(self: Path, target: Path) -> None:
        raise PermissionError(13, "Access denied")

    monkeypatch.setattr(Path, "replace", deny_replace)
    response = client.put(
        "/api/layout", json={"revision": revision, "positions": {"API": [80, 40]}}
    )
    assert response.status_code == 500
    assert "Could not save" in response.json()["detail"]
    assert client.get("/api/snapshot").json()["revision"] == revision
    assert path.read_bytes() == before
