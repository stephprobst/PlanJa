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


def test_published_version(monkeypatch: pytest.MonkeyPatch) -> None:
    def fetch(url: str, timeout: int):
        assert url == "https://pypi.org/pypi/planja/1.2.3/json"
        return nullcontext()

    monkeypatch.setattr(build_docs, "urlopen", fetch)
    note = build_docs.release_note("1.2.3")
    assert "https://pypi.org/project/planja/1.2.3/" in note
    assert "later changes" in note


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


def test_theme_manifest_uses_exact_releases_and_terms() -> None:
    manifest = "Package: @scope/example@1.2.3\nLicense: MIT\n"
    assert build_docs.theme_packages(manifest) == {"@scope/example": ("1.2.3", "MIT")}
    for invalid in (
        "",
        manifest * 2,
        manifest.splitlines()[0],
        manifest.replace("1.2.3", "latest"),
    ):
        with pytest.raises(ValueError, match="manifest"):
            build_docs.theme_packages(invalid)


def test_read_upstream_notices_and_linked_w3c_terms(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="licence"):
        build_docs.theme_text(tmp_path, "MIT")
    (tmp_path / "LICENSE.md").write_text("See 2015/copyright-software-and-document")
    (tmp_path / "NOTICE").write_text("Original author")
    text = build_docs.theme_text(tmp_path, "W3C")
    assert "Original author" in text
    assert "2015/copyright-software-and-document" in text
    assert "W3C Software and Document Short Notice" in text


def test_stale_theme_lock_fails_before_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build_docs, "THEME", tmp_path)
    (tmp_path / "package-lock.json").write_text(
        '{"packages":{"":{"dependencies":{"example":"1.0.0"}},'
        '"node_modules/example":{"version":"1.0.0","license":"MIT"}}}'
    )
    with pytest.raises(ValueError, match="refresh-theme"):
        build_docs.javascript_licences("Package: example@2.0.0\nLicense: MIT", False)
    with pytest.raises(ValueError, match="declaration"):
        build_docs.javascript_licences("Package: example@1.0.0\nLicense: ISC", False)
