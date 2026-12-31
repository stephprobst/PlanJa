from contextlib import nullcontext
from email.message import Message
from importlib.metadata import PathDistribution
from pathlib import Path
from urllib.error import HTTPError

import pytest

from scripts import build_docs


def test_planja_notices_keep_licence_headings() -> None:
    licence = "```text\n## Terms\nKeep this heading.\n```"
    source = f"# Third-party notices\n\n## One\n\n{licence}\n\n## Two\n\n{licence}"
    result = build_docs.planja_notices(source)
    assert result.strip() == f"### One\n\n{licence}\n\n### Two\n\n{licence}"


def test_missing_theme_licence_fails_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        build_docs, "distribution", lambda name: PathDistribution(tmp_path)
    )
    with pytest.raises(ValueError, match="licence"):
        build_docs.theme_notices()


def test_theme_notices_follow_installed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    info = tmp_path / "theme.dist-info"
    (info / "licenses").mkdir(parents=True)
    (info / "METADATA").write_text("Version: 1.2.3")
    (info / "licenses/LICENSE").write_text("Theme terms")
    templates = tmp_path / "zensical_ui/templates"
    scripts = templates / "assets/javascripts"
    scripts.mkdir(parents=True)
    (scripts / "LICENSE").write_text("Upstream JavaScript notice")
    icons = templates / ".icons/example"
    icons.mkdir(parents=True)
    (icons / "license.svg").write_text("Image data")
    (icons / "LICENSE.md").write_text("Icon terms")
    monkeypatch.setattr(build_docs, "distribution", lambda name: PathDistribution(info))

    notices = build_docs.theme_notices()
    assert "Zensical UI 1.2.3" in notices
    assert "Theme terms" in notices
    assert "Upstream JavaScript notice" in notices
    assert "Icon terms" in notices
    assert "Image data" not in notices

    (icons / "LICENSE.md").write_text("")
    with pytest.raises(ValueError, match="example icons"):
        build_docs.theme_notices()


def test_published_version(monkeypatch: pytest.MonkeyPatch) -> None:
    def fetch(url: str, timeout: int):
        assert url == "https://pypi.org/pypi/planja/1.2.3/json"
        return nullcontext()

    monkeypatch.setattr(build_docs, "urlopen", fetch)
    note = build_docs.release_note("1.2.3")
    assert "https://pypi.org/project/planja/1.2.3/" in note
    assert "later changes" in note


def test_site_requires_reviewed_theme_and_javascript_credits() -> None:
    page = """
    <h3>Additional JavaScript notices (Zensical UI 1.0)</h3>
    <pre>Copyright (c) Zeno Rocha
    Copyright (c) 2017 Scott Corgan
    Copyright (c) 2015 Tiancheng "Timothy" Gu
    W3C Software Notice and Document License (2015-05-13)
    TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION</pre>
    """
    build_docs.check_site_notices(page, "1.0")
    with pytest.raises(ValueError, match="Review.*1.1"):
        build_docs.check_site_notices(page, "1.1")
    with pytest.raises(ValueError, match="Scott Corgan"):
        build_docs.check_site_notices(page.replace("Scott Corgan", ""), "1.0")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (HTTPError("", 404, "missing", Message(), None), "not on PyPI yet"),
        (HTTPError("", 503, "unavailable", Message(), None), "Check release status"),
        (TimeoutError(), "Check release status"),
    ],
)
def test_missing_or_unknown_version(
    error: OSError, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(url: str, timeout: int):
        raise error

    monkeypatch.setattr(build_docs, "urlopen", fail)
    note = build_docs.release_note("1.2.3")
    assert "1.2.3" in note
    assert expected in note
