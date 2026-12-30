import shutil
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from planja.cli import _open_when_ready, app

runner = CliRunner()


def test_commands_default_to_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert runner.invoke(app, ["--help"]).exit_code == 0
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert (tmp_path / ".gitignore").read_text() == "/.planja/\n"
    assert not list(tmp_path.glob("*.schema.json"))
    before = {
        path: path.stat().st_mtime_ns for path in tmp_path.rglob("*") if path.is_file()
    }
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 1
    assert all(
        path.name in result.output for path in before if path.name != ".gitignore"
    )
    assert runner.invoke(app, ["validate"]).exit_code == 0
    assert {
        path: path.stat().st_mtime_ns for path in tmp_path.rglob("*") if path.is_file()
    } == before
    schemas = tmp_path / ".planja"
    expected = {p.name: p.read_bytes() for p in schemas.iterdir()}
    shutil.rmtree(schemas)
    assert runner.invoke(app, ["schema"]).exit_code == 0
    assert {p.name: p.read_bytes() for p in schemas.iterdir()} == expected


def test_init_preserves_existing_ignore_rules(tmp_path: Path) -> None:
    ignore = tmp_path / ".gitignore"
    original = b"# Local files\r\n*.tmp"
    ignore.write_bytes(original)
    assert runner.invoke(app, ["init", "--empty", str(tmp_path)]).exit_code == 0
    assert ignore.read_bytes() == original + b"\r\n/.planja/\r\n"
    for name in ("config", "project"):
        header = (tmp_path / f"{name}.yaml").read_text().splitlines()[0]
        assert header == f"# yaml-language-server: $schema=./.planja/{name}.schema.json"
        assert (tmp_path / ".planja" / f"{name}.schema.json").is_file()


@pytest.mark.parametrize("rule", [b".planja/", b"/.planja/"])
def test_init_keeps_existing_planja_rule(tmp_path: Path, rule: bytes) -> None:
    ignore = tmp_path / ".gitignore"
    ignore.write_bytes(rule)
    assert runner.invoke(app, ["init", str(tmp_path)]).exit_code == 0
    assert ignore.read_bytes() == rule


def test_init_checks_conflicts_before_changing_ignore_rules(tmp_path: Path) -> None:
    ignore = tmp_path / ".gitignore"
    ignore.write_bytes(b"*.tmp")
    (tmp_path / "project.yaml").write_text("{}")
    assert runner.invoke(app, ["init", str(tmp_path)]).exit_code == 1
    assert ignore.read_bytes() == b"*.tmp"


def test_validation_distinguishes_warnings_from_errors(tmp_path: Path) -> None:
    folder = str(tmp_path)
    assert runner.invoke(app, ["init", "--empty", folder]).exit_code == 0
    project = tmp_path / "project.yaml"
    assert project.read_text().strip().endswith("{}")
    project.write_text(
        "Test: {title: Test, description: Ideas, owner: Bea, depends_on: [Missing]}"
    )
    check = runner.invoke(app, ["validate", folder])
    assert check.exit_code == 0 and "Warning" in check.output
    (tmp_path / "status.md").write_bytes(b"\xff")
    check = runner.invoke(app, ["validate", folder])
    assert check.exit_code == 1 and "status.md" in check.output
    (tmp_path / "status.md").write_text("Meeting notes")
    (tmp_path / "layout.yaml").write_text("Test: [true, 20]")
    check = runner.invoke(app, ["validate", folder])
    assert check.exit_code == 1 and "layout.yaml" in check.output
    project.write_text("Test: [")
    check = runner.invoke(app, ["validate", folder])
    assert check.exit_code == 1 and "project.yaml:" in check.output
    assert runner.invoke(app, ["schema", folder]).exit_code == 1
    assert (
        runner.invoke(app, ["run", "--no-browser", str(tmp_path / "missing")]).exit_code
        == 1
    )


@pytest.mark.parametrize(
    "manual,opened", [(True, False), (False, True), (False, False)]
)
def test_private_link_output(
    manual: bool,
    opened: bool,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = uvicorn.Server(uvicorn.Config("planja"))
    server.started = True
    link = "http://127.0.0.1:8765/#session=test"
    attempts = []

    def launch(url: str) -> bool:
        attempts.append(url)
        return opened

    monkeypatch.setattr("planja.cli.webbrowser.open", launch)
    _open_when_ready(server, link, manual)
    assert attempts == ([] if manual else [link])
    assert (link in capsys.readouterr().out) == (not opened)
