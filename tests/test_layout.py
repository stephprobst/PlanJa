import os
from pathlib import Path

import pytest

from planja.layout import Conflict, LayoutChange, Text, read_layout, save_layout
from planja.model import Invalid, initialize, load_plan, refresh_schemas


@pytest.mark.parametrize(
    "text",
    [
        "A: [1, 2]\na: [2, 3]",
        "A: [.inf, 2]",
        "A: [0, .nan]",
        "A: [1]",
        "false: [1, 2]",
        "A: [true, 1]",
        "A: ['2', 3]",
        "not a mapping",
    ],
)
def test_bad_layout_is_never_replaced(tmp_path: Path, text: str) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text(text)
    with pytest.raises(Invalid):
        save_layout(path, LayoutChange(revision="test", positions={}), {})
    assert path.read_text() == text


def test_external_edits_and_complete_reset(tmp_path: Path) -> None:
    ids = {"api": "API", "true": "true"}
    path = tmp_path / "layout.yaml"
    path.write_text("Api: [1, 2]\nRemoved: [40, 20]")
    first = read_layout(path)[1]
    result, revision = save_layout(
        path,
        LayoutChange(revision=first, positions={"api": (40, 20), "true": (-0.5, 0)}),
        ids,
    )
    assert result.positions == {"API": (40, 20), "Removed": (40, 20), "true": (-0.5, 0)}
    assert read_layout(path) == (result, revision)
    change = LayoutChange(revision=revision, positions={"api": (0, 0)}, reset=True)
    with pytest.raises(Conflict):
        save_layout(path, change, ids)
    change.positions["true"] = (40, 0)
    save_layout(path, change, ids)
    assert read_layout(path)[0].positions == {"API": (0, 0), "true": (40, 0)}
    change.revision = read_layout(path)[1]
    path.write_text("API: [100, 200]")
    with pytest.raises(Conflict):
        save_layout(path, change, ids)
    assert path.read_text() == "API: [100, 200]"


def test_generated_positions_only_fill_missing_cards(tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text("A: [1, 2]")
    change = LayoutChange(
        revision=read_layout(path)[1],
        positions={"B": (3, 4)},
        generated={"Removed": (0, 0), "a": (0, 0), "B": (0, 0), "c": (5, 6)},
    )
    ids = {"a": "A", "b": "B", "c": "C"}
    saved, revision = save_layout(path, change, ids)
    assert saved.positions == {"A": (1, 2), "B": (3, 4), "C": (5, 6)}
    assert read_layout(path) == (saved, revision)
    change.revision = revision
    change.positions = {"Removed": (7, 8)}
    with pytest.raises(ValueError):
        save_layout(path, change, ids)


def test_save_keeps_layout_comments(tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text("# Plan\nApi: [1, 2] # Start here\nB:\n- 3 # x\n- 4 # y\n")
    change = LayoutChange(
        revision=read_layout(path)[1], positions={"API": (5, 6), "B": (7, 8)}
    )
    saved = save_layout(path, change, {"api": "API", "b": "B"})
    assert read_layout(path) == saved
    for comment in ("# Plan", "# Start here", "# x", "# y"):
        assert comment in path.read_text()


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
def test_replacements_keep_permissions(tmp_path: Path) -> None:
    initialize(tmp_path)
    path = tmp_path / "layout.yaml"
    schema = tmp_path / ".planja/project.schema.json"
    path.write_text("A: [1, 2]")
    path.chmod(0o664)
    schema.chmod(0o640)
    change = LayoutChange(revision=read_layout(path)[1], positions={"A": (5, 6)})
    save_layout(path, change, {"a": "A"})
    (tmp_path / "project.yaml").write_text("{}")
    refresh_schemas(tmp_path, load_plan(tmp_path))
    assert path.stat().st_mode & 0o777 == 0o664
    assert schema.stat().st_mode & 0o777 == 0o640


def test_refuse_layout_symlink(tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    target = tmp_path / "other.yaml"
    target.write_text("{}")
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("This system does not allow symlinks.")
    with pytest.raises(Invalid):
        read_layout(path)


def test_retry_locked_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text("A: [1, 2]")
    read = Path.read_bytes

    def locked_once(self: Path) -> bytes:
        monkeypatch.setattr(Path, "read_bytes", read)
        raise PermissionError(13, "Access denied")

    monkeypatch.setattr(Path, "read_bytes", locked_once)
    assert read_layout(path)[0].positions == {"A": (1, 2)}


@pytest.mark.parametrize("external_edit", [False, True])
def test_retry_locked_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, external_edit: bool
) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text("A: [1, 2]")
    change = LayoutChange(revision=read_layout(path)[1], positions={"A": (3, 4)})
    replace = Path.replace
    attempts = 0

    def locked_once(self: Path, target: Path) -> Path:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            if external_edit:
                target.write_text("A: [5, 6]")
            raise PermissionError(13, "Access denied")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", locked_once)
    if external_edit:
        with pytest.raises(Conflict):
            save_layout(path, change, {"a": "A"})
        assert attempts == 1 and read_layout(path)[0].positions == {"A": (5, 6)}
    else:
        saved = save_layout(path, change, {"a": "A"})
        assert attempts == 2 and read_layout(path) == saved
        assert saved[0].positions == {"A": (3, 4)}
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    ("pasted", "expected"),
    [
        ("a\nb\u2028c\x85d\u2029e\rf\r\ng\n", "a\nb\nc\nd\ne\nf\ng\n"),
        ("Title\nFirst\vSecond\fThird", "Title\nFirst\nSecond\nThird"),
        ("A\x00\x08\tB\nC\x0e\x1f\x7f\x80\x9fD", "A\tB\nCD"),
    ],
)
def test_pasted_text_round_trip(tmp_path: Path, pasted: str, expected: str) -> None:
    path = tmp_path / "layout.yaml"
    note = Text(
        type="text",
        x=0,
        y=0,
        color="#123456",
        text=pasted,
        font_size=20,
    )
    change = LayoutChange(
        revision=read_layout(path)[1], positions={}, annotations=[note]
    )
    saved = save_layout(path, change, {})
    assert read_layout(path) == saved
    assert note.text == expected


@pytest.mark.parametrize("encoded", [b"A: [", b"A: [9, 9]"])
def test_check_encoded_layout_before_replacing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, encoded: bytes
) -> None:
    path = tmp_path / "layout.yaml"
    path.write_bytes(b"A: [1, 2]")
    change = LayoutChange(revision=read_layout(path)[1], positions={"A": (3, 4)})
    monkeypatch.setattr("planja.layout._encode", lambda *_: encoded)
    with pytest.raises(ValueError, match="The file is unchanged"):
        save_layout(path, change, {"a": "A"})
    assert path.read_bytes() == b"A: [1, 2]"


def test_annotations_survive_card_moves_and_auto_layout(tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    path.write_text("# Plan\nA: [0, 0] # Keep\nRemoved: [0, 100]\n")
    ids = {"a": "A"}
    notes = [
        {
            "type": "text",
            "x": -5,
            "y": 2.5,
            "color": "#aabbcc",
            "text": "First\n\nLast",
            "font_size": 22,
        },
        {
            "type": "box",
            "x": -8,
            "y": -10,
            "color": "#123ABC",
            "width": 90,
            "height": 70,
            "line_width": 1.5,
        },
    ]
    change = LayoutChange.model_validate(
        {"revision": read_layout(path)[1], "positions": {}, "annotations": notes}
    )
    saved, revision = save_layout(path, change, ids)
    assert read_layout(path) == (saved, revision)
    assert [item.model_dump() for item in saved.annotations] == notes
    assert "text: |-" in path.read_text()
    for reset in (False, True):
        move = LayoutChange(revision=revision, positions={"A": (20, 40)}, reset=reset)
        layout, revision = save_layout(path, move, ids)
        assert read_layout(path) == (layout, revision)
        assert layout.annotations == saved.annotations
        assert ("Removed" in layout.positions) != reset
    clear = LayoutChange(revision=revision, positions={}, annotations=[])
    save_layout(path, clear, ids)
    assert "_annotations" not in path.read_text()
    assert "# Keep" in path.read_text()
    assert read_layout(path)[0].annotations == []


@pytest.mark.parametrize(
    "invalid",
    [
        "type: ellipse",
        "type: text, text: Hello, font_size: 0",
        "type: text, text: false, font_size: 18",
        "type: text, text: Hello, font_size: 18, bold: true",
        "type: box, width: 10, height: .inf, line_width: 1",
        "type: box, width: -1, height: 20, line_width: 1",
        "type: box, width: 10, height: 20, line_width: true",
    ],
)
def test_bad_annotation_never_replaced(tmp_path: Path, invalid: str) -> None:
    path = tmp_path / "layout.yaml"
    text = f"_annotations:\n- {{x: 0, y: 1, color: '#AABBCC', {invalid}}}\n"
    path.write_text(text)
    with pytest.raises(Invalid) as error:
        save_layout(path, LayoutChange(revision="test", positions={}), {})
    assert error.value.diagnostics[0]["line"] == 2
    assert path.read_text() == text
