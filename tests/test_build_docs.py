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
