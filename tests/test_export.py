"""Check the exact data that leaves the project in a standalone map."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from planja.cli import app
from planja.model import initialize

runner = CliRunner()


def snapshot(html: str) -> dict:
    data = html.split('<script type="application/json" id="planja-data">')[1]
    return json.loads(data.split("</script>")[0])


def test_export_includes_status_and_only_public_data(tmp_path: Path) -> None:
    project = tmp_path / "Launch"
    initialize(project)
    config = project / "config.yaml"
    config.write_text(
        config.read_text().replace("required: true", "options: [Alice, PrivateOption]")
    )
    (project / "project.yaml").write_text(
        "API: {title: Publish, description: Ready, owner: Alice, team: Platform, depends_on: [Review]}"
    )
    (project / "layout.yaml").write_text(
        "api: [20, 40]\nRetiredCard: [80, 100]\n_annotations:\n"
        "  - {type: text, x: 10, y: 20, text: Friday, color: '#123456', font_size: 16}\n"
    )
    notes = "# Résumé\n</ScRiPt><script>alert(1)</script>"
    (project / "status.md").write_bytes(notes.encode("utf-8"))
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    output = tmp_path / "plan.html"
    output.write_text("old export")
    result = runner.invoke(app, ["export", str(project), "--output", str(output)])
    assert result.exit_code == 0 and "Warning" in result.output
    assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file()} == before
    html = output.read_text(encoding="utf-8")
    assert "<style>" in html and '<script type="module">' in html
    assert "default-src 'none'" in html
    root = Path(__file__).parents[1]
    notices = (root / "docs/licenses/frontend.txt").read_text(encoding="utf-8").strip()
    viewer = (root / "src/planja/static/index.html").read_text(encoding="utf-8")
    for page in (viewer, html):
        credits = page.split('<script type="text/plain" id="licenses">')[1].split(
            "</script>"
        )[0]
        assert notices and notices in credits
    assert "</ScRiPt>" not in html
    data = snapshot(html)
    assert data["settings"]["locked"] and data["settings"]["statusOpen"]
    plan = data["plan"]
    assert plan["name"] == "Launch" and plan["statusMarkdown"] == notes
    assert plan["layout"] == {"API": [20, 40]}
    assert plan["annotations"][0]["text"] == "Friday"
    assert plan["cards"][0]["fields"] == {"owner": "Alice"}
    assert plan["cards"][1]["placeholder"]
    assert plan["edges"] == [{"source": "Review", "target": "API"}]
    assert "team" not in plan["config"]["fields"]
    assert all(
        s not in json.dumps(data) for s in ("Platform", "RetiredCard", "PrivateOption")
    )
    assert plan["diagnostics"] == []


def test_export_current_folder_without_status_or_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    initialize(tmp_path)
    assert runner.invoke(app, ["export", "-o", "map.html"]).exit_code == 0
    data = snapshot(Path("map.html").read_text(encoding="utf-8"))
    assert not data["settings"]["statusOpen"]
    assert data["plan"]["statusMarkdown"] is None
    assert data["plan"]["layout"] == {}
    assert len(data["plan"]["cards"]) == 6
    assert not Path("layout.yaml").exists()


@pytest.mark.parametrize(
    "name,contents",
    [("project.yaml", b"["), ("status.md", b"\xff"), ("layout.yaml", b"API: [1]")],
)
def test_invalid_input_keeps_previous_export(
    tmp_path: Path, name: str, contents: bytes
) -> None:
    initialize(tmp_path)
    (tmp_path / name).write_bytes(contents)
    output = tmp_path / "map.html"
    output.write_text("previous")
    result = runner.invoke(app, ["export", str(tmp_path), "-o", str(output)])
    assert result.exit_code == 1 and name in result.output
    assert output.read_text() == "previous"


def export_link(target: Path) -> Path:
    link = target.with_name("plan.html")
    try:
        link.symlink_to(target.name)
    except OSError:
        pytest.skip("This system does not allow symlinks.")
    return link


def test_export_updates_symlink_target_and_keeps_permissions(tmp_path: Path) -> None:
    initialize(tmp_path)
    target = tmp_path / "private.html"
    target.write_text("old")
    target.chmod(0o600)
    link = export_link(target)

    result = runner.invoke(app, ["export", str(tmp_path), "-o", str(link)])
    assert result.exit_code == 0
    assert link.is_symlink()
    assert snapshot(target.read_text(encoding="utf-8"))["plan"]["cards"]
    if os.name == "posix":
        assert target.stat().st_mode & 0o777 == 0o600


def test_export_rejects_html_link_to_project_yaml(tmp_path: Path) -> None:
    initialize(tmp_path)
    target = tmp_path / "project.yaml"
    before = target.read_bytes()
    link = export_link(target)

    result = runner.invoke(app, ["export", str(tmp_path), "-o", str(link)])
    assert result.exit_code == 1 and "project.yaml" in result.output
    assert link.is_symlink()
    assert target.read_bytes() == before


def test_export_checks_output_and_viewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    source = tmp_path / "project.yaml"
    before = source.read_bytes()
    args = ["export", str(tmp_path), "-o"]
    assert runner.invoke(app, [*args, str(source)]).exit_code == 1
    assert source.read_bytes() == before
    monkeypatch.setattr("planja.export.VIEWER", tmp_path / "missing.html")
    output = tmp_path / "map.html"
    result = runner.invoke(app, [*args, str(output)])
    assert result.exit_code == 1 and "build the frontend" in result.output
    assert not output.exists()
