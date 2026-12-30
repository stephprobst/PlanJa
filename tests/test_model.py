"""Examples double as fixtures. Keep tests independent of command and HTTP code."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from planja.model import (
    EXAMPLES,
    ID_PATTERN,
    Invalid,
    initialize,
    load_plan,
    read_yaml,
    refresh_schemas,
)
from planja.schemas import config_schema


@pytest.fixture
def project(tmp_path: Path) -> Path:
    initialize(tmp_path)
    return tmp_path / "project.yaml"


def schema_for_card(directory: Path) -> dict[str, Any]:
    schema = json.loads((directory / ".planja/project.schema.json").read_bytes())
    return schema["patternProperties"][ID_PATTERN]


def test_examples_and_suggestions(project: Path) -> None:
    directory = project.parent
    assert project.read_bytes() == (EXAMPLES / "project.yaml").read_bytes()
    assert (
        json.loads((directory / ".planja/config.schema.json").read_bytes())
        == config_schema()
    )
    before = {p.name: p.read_bytes() for p in directory.rglob("*") if p.is_file()}
    plan = load_plan(directory)
    assert plan["diagnostics"] == []
    assert len(plan["cards"]) == len(plan["edges"]) == 6
    design, api, migration, review, *_ = plan["cards"]
    assert design["id"] == "Design"
    assert api["depends_on"] == ["Design"]
    assert {"source": "Design", "target": "API"} in plan["edges"]
    assert migration["status"] == "planned"
    assert migration["fields"]["rollback_ready"] is False
    assert "**production**" in review["description"]
    assert not plan["config"]["statuses"]["active"]["completed"]
    assert "background_color" not in plan["config"]["statuses"]["active"]
    assert plan["config"]["statuses"]["done"]["completed"]
    assert plan["config"]["statuses"]["done"]["background_color"] == "#DCFCE7"
    assert list(plan["config"]["fields"]) == [
        "owner",
        "team",
        "effort_days",
        "rollback_ready",
        "issue",
    ]
    schema = schema_for_card(directory)
    assert schema["required"] == ["title", "description", "owner"]
    fields = schema["properties"]
    assert fields["team"]["enum"] == ["Platform", "Operations"]
    assert fields["status"]["enum"] == list(plan["config"]["statuses"])
    assert fields["badges"]["items"]["enum"] == ["external", "risk"]
    known, future = fields["depends_on"]["items"]["anyOf"]
    assert known["enum"] == [card["id"] for card in plan["cards"]]
    for key in ("design", "New-API_2"):
        assert re.fullmatch(future["pattern"], key)
    with pytest.raises(Invalid) as exc:
        initialize(directory, empty=True)
    assert {d["file"] for d in exc.value.diagnostics} == set(before) - {".gitignore"}
    assert {
        p.name: p.read_bytes() for p in directory.rglob("*") if p.is_file()
    } == before


def test_empty_and_schema_refresh(tmp_path: Path) -> None:
    initialize(tmp_path, empty=True)
    plan = load_plan(tmp_path)
    assert plan["cards"] == plan["edges"] == []
    assert schema_for_card(tmp_path)["properties"]["depends_on"]["items"] == {
        "type": "string",
        "pattern": ID_PATTERN,
    }
    project = tmp_path / "project.yaml"
    text = (
        '"true": {title: Test, description: "My notes", owner: yes, effort_days: 0}\n'
    )
    project.write_text(text)
    plan = load_plan(tmp_path)
    (card,) = plan["cards"]
    assert card["id"] == "true"
    assert card["fields"] == {"owner": "yes", "effort_days": 0}
    assert card["badges"] == card["depends_on"] == []
    refresh_schemas(tmp_path, plan)
    assert project.read_text() == text
    assert schema_for_card(tmp_path)["properties"]["depends_on"]["items"]["anyOf"][0][
        "enum"
    ] == ["true"]


def test_cycle_and_placeholder(project: Path) -> None:
    project.write_text("""One: {title: A, description: a, owner: A, depends_on: [two, TWO, Gap]}
Two: {title: B, description: b, owner: B, depends_on: [One, gap]}
""")
    plan = load_plan(project.parent)
    assert len(plan["edges"]) == 4
    first, second, gap = plan["cards"]
    assert first["depends_on"] == ["Two", "Gap"]
    assert second["depends_on"] == ["One", "Gap"]
    assert gap["id"] == "Gap"
    assert gap["placeholder"]
    (warning,) = plan["diagnostics"]
    assert warning["severity"] == "warning"
    assert warning["line"] == 1
    project.write_text(
        project.read_text() + "GAP: {title: C, description: c, owner: C}\n"
    )
    plan = load_plan(project.parent)
    assert not plan["diagnostics"]
    assert not any(c["placeholder"] for c in plan["cards"])
    assert plan["cards"][0]["depends_on"] == ["Two", "GAP"]


@pytest.mark.parametrize(
    "change",
    [
        "owner: true",
        "Owner: Sam",
        "team: platform",
        "title: 1",
        "description: []",
        "status: activee",
        "badges: [new]",
        "depends_on: 42",
        "depends_on: [true]",
        "effort_days: false",
        "effort_days: .nan",
        "effort_days: '5'",
        "rollback_ready: 0",
        "issue: file:///home",
        "issue: https://",
        "x: 2",
    ],
)
def test_bad_deliverable(project: Path, change: str) -> None:
    fields = {"title": "Title", "description": "Notes", "owner": "Joy"}
    name, value = change.split(": ", 1)
    fields[name] = value
    project.write_text("A:\n" + "".join(f"  {k}: {v}\n" for k, v in fields.items()))
    with pytest.raises(Invalid) as exc:
        load_plan(project.parent)
    (diagnostic,) = exc.value.diagnostics
    assert diagnostic["file"] == "project.yaml"
    assert diagnostic["field"].split(".")[1] == name
    assert diagnostic["line"] == list(fields).index(name) + 2


@pytest.mark.parametrize(
    ("old", "bad"),
    [
        ("width: 280", "width: 0"),
        ("height: 160", "height: true"),
        ("default_status: planned", "default_status: new"),
        ("#64748B", "red"),
        ('"#DCFCE7"', '"#abc"'),
        ('"#DCFCE7"', "null"),
        ("label: High risk", 'label: High risk, background_color: "#DCFCE7"'),
        ("label: Done", "label: '  '"),
        ("[Platform, Operations]", "[Platform, true]"),
        ("owner:", "title:"),
        ("type: url", "type: typo"),
        ("show_in: card", "show_in: all"),
        ("completed: true", "completes: true"),
    ],
)
def test_bad_config(project: Path, old: str, bad: str) -> None:
    config = project.with_name("config.yaml")
    config.write_text(config.read_text().replace(old, bad))
    with pytest.raises(Invalid) as exc:
        load_plan(project.parent)
    assert exc.value.diagnostics[0]["file"] == "config.yaml"


@pytest.mark.parametrize(
    "text", ["true: {}", "1x: {}", "API: {}\napi: {}", "API: {}\nAPI: {}", "[]", ""]
)
def test_invalid_keys(project: Path, text: str) -> None:
    project.write_text(text)
    with pytest.raises(Invalid):
        load_plan(project.parent)


def test_required_field_and_default_visibility(project: Path) -> None:
    project.write_text("A: {title: Title, description: Desc}\n")
    with pytest.raises(Invalid, match="A.owner"):
        load_plan(project.parent)
    config = project.with_name("config.yaml")
    config.write_text(
        config.read_text().replace("    required: true\n    show_in: both\n", "")
    )
    owner = load_plan(project.parent)["config"]["fields"]["owner"]
    assert owner == {
        "type": "string",
        "label": "owner",
        "required": False,
        "show_in": "both",
    }


@pytest.mark.parametrize(
    "data", [b"\xff", b"x: [", b"A: !!python/object/new:tuple []", b"A: !!bool broken"]
)
def test_invalid_yaml(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "project.yaml"
    path.write_bytes(data)
    with pytest.raises(Invalid):
        read_yaml(path)


def test_read_retries_brief_project_lock(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read = Path.read_bytes
    attempts = 0

    def locked_once(self: Path) -> bytes:
        nonlocal attempts
        if self == project:
            attempts += 1
            if attempts == 1:
                raise PermissionError(13, "Access denied")
        return read(self)

    monkeypatch.setattr(Path, "read_bytes", locked_once)
    assert load_plan(project.parent)["cards"]
    assert attempts == 2


def test_read_reports_file_check_error(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: Path) -> None:
        raise OSError(5, "Drive unavailable")

    monkeypatch.setattr(Path, "lstat", fail)
    with pytest.raises(Invalid, match="project.yaml.*Drive unavailable"):
        read_yaml(project)


def test_schema_folder_cannot_be_a_file(tmp_path: Path) -> None:
    path = tmp_path / ".planja"
    path.write_text("Keep")
    with pytest.raises(Invalid, match="regular folder"):
        initialize(tmp_path)
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_text() == "Keep"


def test_schema_folder_cannot_redirect_writes(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    folder = tmp_path / "plan"
    folder.mkdir()
    try:
        (folder / ".planja").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("This system does not allow symlinks.")
    with pytest.raises(Invalid, match="regular folder"):
        initialize(folder)
    with pytest.raises(Invalid, match="regular folder"):
        refresh_schemas(folder, load_plan(EXAMPLES))
    assert not list(outside.iterdir())
    assert not (folder / ".gitignore").exists()


def test_refresh_does_not_replace_user_files(project: Path) -> None:
    plan = load_plan(project.parent)
    target = project.parent / ".planja/project.schema.json"
    target.write_text("{}")
    with pytest.raises(Invalid, match="project.schema.json"):
        refresh_schemas(project.parent, plan)
    assert target.read_text() == "{}"


def test_refresh_does_not_replace_symlinks(project: Path) -> None:
    plan = load_plan(project.parent)
    target = project.parent / ".planja/project.schema.json"
    target.unlink()
    try:
        target.symlink_to(project)
    except OSError:
        pytest.skip("This system does not allow symlinks.")
    with pytest.raises(Invalid, match="project.schema.json"):
        refresh_schemas(project.parent, plan)
    assert target.is_symlink()
