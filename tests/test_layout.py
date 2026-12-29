from pathlib import Path

import pytest

from planja.layout import Conflict, LayoutChange, read_layout, save_layout
from planja.model import Invalid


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
    assert result == {"API": (40, 20), "Removed": (40, 20), "true": (-0.5, 0)}
    assert read_layout(path) == (result, revision)
    change = LayoutChange(revision=revision, positions={"api": (0, 0)}, reset=True)
    with pytest.raises(Conflict):
        save_layout(path, change, ids)
    change.positions["true"] = (40, 0)
    save_layout(path, change, ids)
    assert read_layout(path)[0] == {"API": (0, 0), "true": (40, 0)}
    change.revision = read_layout(path)[1]
    path.write_text("API: [100, 200]")
    with pytest.raises(Conflict):
        save_layout(path, change, ids)
    assert path.read_text() == "API: [100, 200]"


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
