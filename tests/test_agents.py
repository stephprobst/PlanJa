from pathlib import Path

import pytest
from ruamel.yaml import YAML
from typer.testing import CliRunner

from planja import agents
from planja.cli import app
from planja.model import Invalid, initialize

runner = CliRunner()
COPILOT = Path(".github/copilot-instructions.md")


def test_init_empty_with_agents(tmp_path: Path) -> None:
    folder = tmp_path / "launch"
    result = runner.invoke(app, ["init", "--empty", "--agents", str(folder)])
    assert result.exit_code == 0, result.output
    assert (folder / "project.yaml").read_text().strip().endswith("{}")
    assert not (folder / COPILOT).exists()
    instructions = (folder / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.SKILL.as_posix() in instructions
    assert "pull request" in instructions
    assert "planja validate" in instructions
    assert "uv tool install planja" not in instructions
    skill = (folder / agents.SKILL).read_text(encoding="utf-8")
    _, header, body = skill.split("---", 2)
    metadata = YAML(typ="safe").load(header)
    assert metadata["name"] == agents.SKILL.parent.name
    assert "pull request" in metadata["description"]
    for term in (
        "uv tool install planja",
        "planja --help",
        "project.yaml",
        "config.yaml",
        "depends_on",
        "PlanJa tasks to review",
        "status.md",
        "_annotations",
        "planja export",
        "sensitive information",
        "https://stephprobst.github.io/PlanJa/user-guide/",
    ):
        assert term in body
    assert runner.invoke(app, ["validate", str(folder)]).exit_code == 0


def test_install_and_upgrade_preserve_project_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert runner.invoke(app, ["agents", "install"]).exit_code == 1
    initialize(tmp_path)
    assert runner.invoke(app, ["agents", "update"]).exit_code == 1
    Path("status.md").write_text("Notes")
    Path("layout.yaml").write_text("Review: [30, 20]")
    plan = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    instructions = Path("AGENTS.md")
    prefix = b"# Team rules\r\n\r\nKeep this."
    suffix = b"\r\n## More rules\r\n"
    instructions.write_bytes(prefix)
    COPILOT.parent.mkdir()
    COPILOT.write_bytes(b"Copilot rules\n")
    install = ["agents", "install", "--copilot"]
    update = ["agents", "update", "--copilot"]
    assert runner.invoke(app, install).exit_code == 0
    assert instructions.read_bytes().startswith(prefix + b"\r\n\r\n" + agents.START)
    assert COPILOT.read_bytes().startswith(b"Copilot rules\n\n")
    instructions.write_bytes(instructions.read_bytes() + suffix)
    files = [instructions, COPILOT, agents.SKILL]
    before = [path.stat().st_mtime_ns for path in files]
    for command in (install, update):
        assert runner.invoke(app, command).exit_code == 0
        assert [path.stat().st_mtime_ns for path in files] == before

    # Simulate a Git checkout with Windows line endings and a new package.
    agents.SKILL.write_bytes(agents.SKILL.read_bytes().replace(b"\n", b"\r\n"))
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "SKILL.md").write_text("Updated skill\n")
    (templates / "AGENTS.md").write_text("New guidance\n")
    monkeypatch.setattr(agents, "TEMPLATES", templates)
    assert runner.invoke(app, install).exit_code == 1
    assert runner.invoke(app, update).exit_code == 0
    assert agents.SKILL.read_bytes().startswith(b"Updated skill\n")
    block = b"\r\n".join([agents.START, b"New guidance", agents.END])
    assert instructions.read_bytes() == prefix + b"\r\n\r\n" + block + b"\r\n" + suffix
    assert (
        COPILOT.read_bytes() == b"Copilot rules\n\n" + block.replace(b"\r", b"") + b"\n"
    )
    assert all(path.read_bytes() == original for path, original in plan.items())


@pytest.mark.parametrize(
    "conflict",
    [
        agents.START,
        agents.END + b"\n" + agents.START,
        agents.START + b"\n" + agents.END + b"\n" + agents.END,
        b"See " + agents.START + b"\n" + agents.END,
    ],
)
def test_bad_markers_stop_init_before_any_writes(
    tmp_path: Path, conflict: bytes
) -> None:
    path = tmp_path / COPILOT
    path.parent.mkdir()
    path.write_bytes(conflict)
    result = runner.invoke(app, ["init", "--copilot", str(tmp_path)])
    assert result.exit_code == 1 and path.name in result.output
    assert list(tmp_path.iterdir()) == [path.parent]
    assert path.read_bytes() == conflict


def test_custom_skill_is_safe(tmp_path: Path) -> None:
    skill = tmp_path / agents.SKILL
    skill.parent.mkdir(parents=True)
    skill.write_bytes(b"Custom skill")
    assert runner.invoke(app, ["init", "--agents", str(tmp_path)]).exit_code == 1
    assert not (tmp_path / "project.yaml").exists()
    assert skill.read_bytes() == b"Custom skill"
    skill.unlink()
    assert runner.invoke(app, ["init", "--copilot", str(tmp_path)]).exit_code == 0
    edited = b"My changes\n" + skill.read_bytes()
    skill.write_bytes(edited)
    assert runner.invoke(app, ["agents", "update", str(tmp_path)]).exit_code == 1
    assert skill.read_bytes() == edited


def test_preserve_non_utf8_instructions(tmp_path: Path) -> None:
    path = tmp_path / "AGENTS.md"
    original = "Team rules".encode("utf-16")
    path.write_bytes(original)
    result = runner.invoke(app, ["init", "--agents", str(tmp_path)])
    assert result.exit_code == 1 and "UTF-8" in result.output
    assert path.read_bytes() == original
    assert not (tmp_path / agents.SKILL).exists()


def test_reject_linked_skill_folder(tmp_path: Path) -> None:
    outside = tmp_path / "other"
    outside.mkdir()
    try:
        (tmp_path / ".agents").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Cannot create symlinks on this system")
    assert runner.invoke(app, ["init", "--agents", str(tmp_path)]).exit_code == 1
    assert not list(outside.iterdir())
    assert not (tmp_path / "project.yaml").exists()


def test_preserve_concurrent_edits(tmp_path: Path) -> None:
    edits = agents.prepare_agents(tmp_path, copilot=False)
    path = tmp_path / "AGENTS.md"
    path.write_bytes(b"Another edit")
    with pytest.raises(Invalid, match="changed"):
        next(edit for edit in edits if edit.path == path).save()
    assert path.read_bytes() == b"Another edit"
