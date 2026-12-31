import os
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Thread

import httpx
import pytest
import uvicorn

from planja.history import History
from planja.model import initialize, load_plan, refresh_schemas
from planja.server import HOST, WATCHED, Project, create_app


@pytest.fixture
def client(tmp_path: Path) -> Generator[httpx.Client]:
    """Exercise Uvicorn directly so tests can consume the event stream."""
    initialize(tmp_path)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
        url = f"http://{HOST}:{port}"
        token = secrets.token_urlsafe(32)
        app = create_app(
            tmp_path, port, token=token, closing=lambda: server.should_exit
        )
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.01)
            with httpx.Client(base_url=url, trust_env=False) as session:
                session.headers["authorization"] = f"Bearer {token}"
                yield session
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def test_private_session_required(client: httpx.Client, tmp_path: Path) -> None:
    revision = client.get("/api/snapshot").json()["revision"]
    auth = client.headers.pop("authorization")
    client.headers["origin"] = str(client.base_url).rstrip("/")
    for headers in [
        {},
        {"authorization": "Bearer expired"},
        {"authorization": auth[:-1]},
    ]:
        for endpoint in ["snapshot", "history", "history/unknown", "events"]:
            with client.stream("GET", f"/api/{endpoint}", headers=headers) as response:
                assert response.status_code == 401
                assert response.headers["www-authenticate"] == "Bearer"
                assert response.headers["cache-control"] == "no-store"
        change = {"revision": revision, "positions": {"API": [40, 20]}}
        assert (
            client.put("/api/layout", headers=headers, json=change).status_code == 401
        )
    assert not (tmp_path / "layout.yaml").exists()
    assert client.get("/api/snapshot", params={"session": auth[7:]}).status_code == 401
    response = client.get("/api/snapshot", headers={"authorization": auth})
    assert response.status_code == 200
    assert auth[7:] not in response.text
    assert "set-cookie" not in response.headers
    assert response.headers["referrer-policy"] == "same-origin"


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


def test_save_notifies_other_windows(client: httpx.Client) -> None:
    client.headers["origin"] = str(client.base_url).rstrip("/")
    revision = client.get("/api/snapshot").json()["revision"]
    with client.stream("GET", "/api/events") as stream:
        events = (line for line in stream.iter_lines() if line.startswith("data:"))
        positions = {"API": [40, 20]}
        saved = client.put(
            "/api/layout", json={"revision": revision, "positions": positions}
        )
        assert saved.status_code == 200 and next(events)
        current = client.get("/api/snapshot").json()
        assert current["layout"] == positions
        assert current["revision"] == saved.json()["revision"]


@pytest.mark.parametrize(
    "name", ["project.yaml", "config.yaml", "status.md", "layout.yaml"]
)
def test_watcher_retries_unreadable_file_without_another_edit(
    client: httpx.Client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    path = tmp_path / name
    edits = {
        "project.yaml": (tmp_path / "project.yaml")
        .read_text()
        .replace("Verify:", "Check:"),
        "config.yaml": (tmp_path / "config.yaml")
        .read_text()
        .replace("width: 280", "width: 320"),
        "status.md": "New notes",
        "layout.yaml": "API: [2, 3]",
    }
    read = Path.read_bytes
    locked = True

    def intermittent(self: Path) -> bytes:
        if self == path and locked:
            raise OSError(5, "Drive unavailable")
        return read(self)

    monkeypatch.setattr(Path, "read_bytes", intermittent)
    with client.stream("GET", "/api/events") as stream:
        events = (line for line in stream.iter_lines() if line.startswith("data:"))
        path.write_text(edits[name])
        assert next(events)
        failed = client.get("/api/snapshot").json()
        assert failed["diagnostics"][0]["file"] == name
        assert failed["cards"]
        locked = False
        assert next(events)
        recovered = client.get("/api/snapshot").json()
        assert not recovered["diagnostics"]
        if name == "project.yaml":
            assert recovered["cards"][-1]["id"] == "Check"
        elif name == "config.yaml":
            assert recovered["config"]["card"]["width"] == 320
        elif name == "status.md":
            assert recovered["statusMarkdown"] == "New notes"
        else:
            assert recovered["layout"] == {"API": [2, 3]}


def test_watcher_catches_up_after_error(
    client: httpx.Client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refresh = Project.refresh
    failed = False

    def fail_once(self: Project, files: set[str]) -> bool:
        nonlocal failed
        if not failed:
            failed = True
            raise OSError("Drive unavailable")
        return refresh(self, files)

    monkeypatch.setattr(Project, "refresh", fail_once)
    with client.stream("GET", "/api/events") as stream:
        events = (line for line in stream.iter_lines() if line.startswith("data:"))
        notes = tmp_path / "status.md"
        notes.write_text("First edit")
        assert next(events)
        issue = client.get("/api/snapshot").json()["diagnostics"][0]
        assert "Live updates" in issue["message"]
        assert next(events)
        recovered = client.get("/api/snapshot").json()
        assert recovered["statusMarkdown"] == "First edit"
        assert not recovered["diagnostics"]
        notes.write_text("Second edit")
        assert next(events)
        assert client.get("/api/snapshot").json()["statusMarkdown"] == "Second edit"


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
        assert '"Check"' in (tmp_path / ".planja/project.schema.json").read_text()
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


def test_status_updates(client: httpx.Client, tmp_path: Path) -> None:
    path = tmp_path / "status.md"
    with client.stream("GET", "/api/events") as stream:
        events = (line for line in stream.iter_lines() if line.startswith("data:"))
        original = client.get("/api/snapshot").json()
        assert original["statusMarkdown"] is None
        for data, expected in [
            (b"# Meeting", "# Meeting"),
            (b"\xff", None),
            ("# Résumé".encode("utf-8-sig"), "# Résumé"),
            (None, None),
        ]:
            if data is None:
                path.unlink()
            else:
                path.write_bytes(data)
            assert next(events)
            current = client.get("/api/snapshot").json()
            assert current["statusMarkdown"] == expected
            assert current["cards"] == original["cards"]
            assert current["revision"] == original["revision"]
            if data == b"\xff":
                assert current["diagnostics"][0]["file"] == "status.md"
            else:
                assert not current["diagnostics"]


@pytest.mark.skipif(os.name != "nt", reason="Windows executable search order")
def test_history_ignores_git_in_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "git.exe").write_bytes(b"Not an executable")
    monkeypatch.setenv("PATH", f".;{tmp_path}", prepend=os.pathsep)
    assert History(tmp_path)._git("--version").startswith(b"git version")


def test_history_is_optional(
    client: httpx.Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get("/api/history").json() == []
    monkeypatch.setenv("PATH", "")
    assert client.get("/api/history").json() == []
    assert client.get("/api/snapshot").json()["cards"]


def git(path: Path, *args: str) -> str:
    if not shutil.which("git"):
        pytest.skip("This test needs Git.")
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(path),
            "-c",
            "user.name=Tests",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgSign=false",
            "-c",
            "core.autocrlf=false",
            *args,
        ],
        text=True,
    ).strip()


def commit(path: Path, message: str) -> str:
    git(path, "add", ".")
    git(path, "commit", "-qm", message)
    return git(path, "rev-parse", "HEAD")


def test_open_and_reload_keep_git_clean(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    folder = tmp_path / "plan"
    initialize(folder)
    layout = folder / "layout.yaml"
    layout.write_bytes(
        b"api: [20, 40]  # Keep this position\n_annotations:\n"
        b"- {type: text, x: 8, y: 2, color: '#556677', font_size: 24, text: Review}\n"
    )
    commit(tmp_path, "First plan")
    assert set(git(folder, "ls-files").splitlines()) == {
        ".gitignore",
        "config.yaml",
        "project.yaml",
        "layout.yaml",
    }
    # A fresh clone has neither schema.
    config = folder / ".planja/config.schema.json"
    project = folder / ".planja/project.schema.json"
    shutil.rmtree(folder / ".planja")
    state = Project(folder)
    state.refresh(WATCHED)
    assert state.snapshot()["annotations"][0]["text"] == "Review"
    assert config.exists() and project.exists()
    assert git(tmp_path, "status", "--porcelain") == ""

    plan = folder / "project.yaml"
    plan.write_text(
        plan.read_text() + "\nNew: {title: New, description: Test, owner: Bea}\n"
    )
    commit(tmp_path, "Add a task")
    state.refresh({"project.yaml"})
    assert '"New"' in project.read_text()
    assert state.snapshot()["layout"] == {"API": (20, 40)}
    assert git(tmp_path, "status", "--porcelain") == ""


def test_automatic_refresh_skips_only_tracked_schemas(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    folder = tmp_path / "plan"
    initialize(folder)
    project = folder / ".planja/project.schema.json"
    config = folder / ".planja/config.schema.json"
    git(folder, "add", "-f", ".planja/project.schema.json")
    (folder / "project.yaml").write_text("{}")
    commit(tmp_path, "Plan with an outdated tracked schema")
    config.unlink()
    state = Project(folder)
    state.refresh(WATCHED)
    (issue,) = state.snapshot()["diagnostics"]
    assert issue["file"] == project.name and issue["severity"] == "warning"
    assert config.exists()
    assert git(tmp_path, "status", "--porcelain") == ""
    assert not (folder / "layout.yaml").exists()

    project.unlink()
    state.refresh({"project.yaml"})
    assert not project.exists()
    refresh_schemas(folder, load_plan(folder))
    assert project.exists() and '"Design"' not in project.read_text()


def test_missing_git_preserves_schemas_in_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(tmp_path, "init", "-q")
    initialize(tmp_path)
    (tmp_path / "project.yaml").write_text("{}")
    monkeypatch.setenv("PATH", "")
    state = Project(tmp_path)
    state.refresh(WATCHED)
    assert state.snapshot()["config"]
    assert "Git" in state.snapshot()["diagnostics"][0]["message"]
    assert '"Design"' in (tmp_path / ".planja/project.schema.json").read_text()


def test_history_is_read_only(client: httpx.Client, tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    assert client.get("/api/history").json() == []
    initial = commit(tmp_path, "First plan")
    (tmp_path / "README.md").write_text("Notes")
    unrelated = commit(tmp_path, "Unrelated")
    (tmp_path / "status.md").write_text("Meeting one")
    notes = commit(tmp_path, "Meeting #1 — approved")
    (tmp_path / "layout.yaml").write_text(
        "api: [20, 40]\n_annotations:\n"
        "- {type: text, x: 8, y: 2, color: '#556677', font_size: 24, text: Review}\n"
    )
    layout = commit(tmp_path, "Arrange")
    (tmp_path / "project.yaml").write_text("{}")
    (tmp_path / "status.md").write_text("Unsaved")

    def live_files() -> dict:
        return {
            p: p.read_bytes()
            for folder in (tmp_path, tmp_path / ".planja")
            for p in folder.iterdir()
            if p.is_file()
        }

    # The watcher can load the plan, layout and notes in separate batches.
    deadline = time.monotonic() + 5
    while True:
        live = client.get("/api/snapshot").json()
        if (
            not live["cards"]
            and live["annotations"]
            and live["statusMarkdown"] == "Unsaved"
        ):
            break
        assert time.monotonic() < deadline, live
        time.sleep(0.01)

    before = live_files()
    history = client.get("/api/history").json()
    assert [entry["hash"] for entry in history] == [layout, notes, initial]
    assert history[1]["subject"] == "Meeting #1 — approved"
    assert datetime.fromisoformat(history[1]["date"]).tzinfo
    for invalid in [unrelated, "HEAD", "--help", initial[:8], "0" * 40]:
        assert client.get("/api/history/" + invalid).status_code == 404

    arranged = client.get("/api/history/" + layout).json()
    assert arranged["annotations"][0]["text"] == "Review"
    assert arranged["layout"] == {"API": [20, 40]}
    assert arranged["statusMarkdown"] == "Meeting one"
    assert arranged["project"] == live["project"]
    assert arranged["revision"] != live["revision"]
    assert len(arranged["cards"]) == 6
    first = client.get("/api/history/" + initial).json()
    assert first["annotations"] == []
    assert first["layout"] == {}
    assert first["statusMarkdown"] is None
    assert client.get("/api/snapshot").json() == live
    assert live_files() == before
    assert git(tmp_path, "rev-parse", "HEAD") == layout


def test_bad_versions(client: httpx.Client, tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    path = tmp_path / "project.yaml"
    path.unlink()
    missing = commit(tmp_path, "No plan")
    path.write_text("Test: [")
    invalid = commit(tmp_path, "Incomplete YAML")
    path.write_text("{}")
    (tmp_path / "layout.yaml").write_text("Test: [")
    (tmp_path / "status.md").write_bytes(b"\xff")
    bad_optional = commit(tmp_path, "Bad optional files")

    assert "project.yaml" in client.get("/api/history/" + missing).json()["detail"]
    response = client.get("/api/history/" + invalid)
    assert response.status_code == 422
    assert "project.yaml" in response.json()["detail"]
    plan = client.get("/api/history/" + bad_optional).json()
    assert plan["config"] and not plan["layoutValid"]
    assert {d["file"] for d in plan["diagnostics"]} == {"status.md", "layout.yaml"}


def test_project_in_nested_folder(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    project = tmp_path / "Group one" / "map"
    initialize(project)
    (project / "status.md").write_text("Project")
    initial = commit(tmp_path, "Project")
    (tmp_path / "status.md").write_text("Another plan")
    commit(tmp_path, "Unrelated")
    history = History(project)
    assert [c["hash"] for c in history.commits()] == [initial]
    assert history.snapshot(initial)["statusMarkdown"] == "Project"


def test_history_follows_merges_on_current_branch(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    initialize(tmp_path)
    first = commit(tmp_path, "Start")
    branch = git(tmp_path, "branch", "--show-current")
    git(tmp_path, "checkout", "-qb", "planning-session")
    (tmp_path / "status.md").write_text("Approved")
    commit(tmp_path, "Agree on scope")
    git(tmp_path, "checkout", "-q", branch)
    git(tmp_path, "merge", "--no-ff", "-qm", "Record meeting", "planning-session")
    merge = git(tmp_path, "rev-parse", "HEAD")
    history = History(tmp_path)
    assert [c["hash"] for c in history.commits()] == [merge, first]
    assert history.snapshot(merge)["statusMarkdown"] == "Approved"


def test_annotation_updates(client: httpx.Client, tmp_path: Path) -> None:
    client.headers["origin"] = str(client.base_url).rstrip("/")
    before = (tmp_path / "project.yaml").read_bytes()
    snapshot = client.get("/api/snapshot").json()
    assert snapshot["annotations"] == []
    note = {
        "type": "text",
        "text": "A\nB",
        "color": "#006699",
        "font_size": 14,
        "x": 1,
        "y": -3,
    }
    change = {"revision": snapshot["revision"], "positions": {}}
    for invalid in [{"color": "red"}, {"x": "2"}, {"background": "#FFFFFF"}]:
        response = client.put(
            "/api/layout", json={**change, "annotations": [note | invalid]}
        )
        assert response.status_code == 422
    response = client.put("/api/layout", json={**change, "annotations": [note]})
    assert response.status_code == 200
    assert (
        client.put("/api/layout", json={**change, "annotations": []}).status_code == 409
    )
    current = client.get("/api/snapshot").json()
    assert current["annotations"] == [note]
    assert current["layout"] == {}
    assert before == (tmp_path / "project.yaml").read_bytes()
