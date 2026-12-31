"""Check registry failures, release dates and licences offline."""

import gzip
import tomllib
from datetime import UTC, datetime
from email.message import Message
from http.client import IncompleteRead
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

import pytest

from scripts import check_dependencies as deps

NOW = datetime(2026, 1, 8, 12, tzinfo=UTC)
CUTOFF = "2026-01-01T12:00:00Z"
TOO_NEW = "2026-01-01T12:00:00.001Z"


@pytest.mark.parametrize("partial", [IncompleteRead(b""), gzip.compress(b"{}")[:-4]])
def test_retry_interrupted_registry_response(
    monkeypatch: pytest.MonkeyPatch, partial: IncompleteRead | bytes
) -> None:
    response = MagicMock()
    response.__enter__.return_value = response
    response.headers = {"Content-Encoding": "gzip"}
    response.read.side_effect = [partial, gzip.compress(b'{"ok": true}')]
    monkeypatch.setattr(deps, "urlopen", Mock(return_value=response))
    sleep = Mock()
    monkeypatch.setattr(deps.time, "sleep", sleep)
    assert deps.metadata("https://example.org") == {"ok": True}
    sleep.assert_called_once_with(1)


@pytest.mark.parametrize(
    ("code", "retry_after", "waits"),
    [(404, "", []), (429, "5", [5, 5]), (429, "300", []), (503, "", [1, 2])],
)
def test_registry_failure_stops_with_package_name(
    monkeypatch: pytest.MonkeyPatch, code: int, retry_after: str, waits: list[int]
) -> None:
    headers = Message()
    headers["Retry-After"] = retry_after
    error = HTTPError("https://example.org", code, "Failed", headers, None)
    request = Mock(side_effect=error)
    monkeypatch.setattr(deps, "urlopen", request)
    delays = []
    monkeypatch.setattr(deps.time, "sleep", delays.append)
    with pytest.raises(SystemExit, match=f"npm/example@1.*{code}"):
        deps.verify([{"name": "example", "version": "1"}])
    assert delays == waits
    assert request.call_count == len(waits) + 1


def test_repeated_truncation_fails_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = Mock(side_effect=IncompleteRead(b""))
    monkeypatch.setattr(deps, "urlopen", request)
    monkeypatch.setattr(deps.time, "sleep", Mock())
    pkg = {"name": "example", "version": "1", "license": "MIT"}
    with pytest.raises(SystemExit, match="npm/example@1.*3 attempts"):
        deps.verify([pkg])
    assert request.call_count == 3


def test_package_managers_apply_the_wait_when_updating() -> None:
    project = tomllib.loads((deps.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["uv"]["exclude-newer"] == "7 days"
    assert (deps.ROOT / "frontend/.npmrc").read_text().strip() == "min-release-age=7"


def test_python_checks_each_locked_artifact(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pkg = {
        "name": "example",
        "version": "1.0",
        "source": {"registry": "https://pypi.org/simple"},
        "sdist": {"hash": "sha256:source"},
        "wheels": [{"hash": "sha256:wheel", "upload-time": CUTOFF}],
    }
    files = [
        {"digests": {"sha256": "source"}, "upload_time_iso_8601": CUTOFF},
        {"digests": {"sha256": "wheel"}, "upload_time_iso_8601": TOO_NEW},
    ]
    monkeypatch.setattr(
        deps, "metadata", lambda url: {"urls": files, "info": {"license": "MIT"}}
    )
    with pytest.raises(ValueError, match="too new"):
        deps.check(pkg, NOW)
    monkeypatch.setattr(deps, "SECURITY_EXCEPTIONS", ("pypi/example@1.0",))
    assert deps.check(pkg, NOW) == "MIT"
    assert "Security exception for pypi/example@1.0" in capsys.readouterr().out
    files[1]["upload_time_iso_8601"] = CUTOFF
    assert deps.check(pkg, NOW) == "MIT"
    assert not capsys.readouterr().out
    files.pop()
    with pytest.raises(KeyError):
        deps.check(pkg, NOW)


@pytest.mark.parametrize("bundled", [True, False])
def test_npm_waits_seven_full_days(
    monkeypatch: pytest.MonkeyPatch, bundled: bool
) -> None:
    pkg = {"name": "@scope/example", "version": "1.0.0", "license": "MIT"}
    if bundled:
        pkg["inBundle"] = True
    else:
        pkg.update(resolved="archive", integrity="sha512:example")
    times = {"1.0.0": TOO_NEW}

    def metadata(url: str) -> dict:
        assert url == "https://registry.npmjs.org/@scope%2Fexample"
        dist = {"tarball": "archive", "integrity": "sha512:example"}
        return {"versions": {"1.0.0": {"dist": dist, "license": "MIT"}}, "time": times}

    monkeypatch.setattr(deps, "metadata", metadata)
    with pytest.raises(ValueError, match="too new"):
        deps.check(pkg, NOW)
    monkeypatch.setattr(deps, "SECURITY_EXCEPTIONS", ("npm/@scope/example@1.0.0",))
    assert deps.check(pkg, NOW) == "MIT"
    if not bundled:
        pkg["integrity"] = "sha512:wrong"
        with pytest.raises(ValueError, match="locked file"):
            deps.check(pkg, NOW)
        pkg["integrity"] = "sha512:example"
    times["1.0.0"] = CUTOFF
    assert deps.check(pkg, NOW) == "MIT"
    times.clear()
    with pytest.raises(KeyError):
        deps.check(pkg, NOW)


def test_exception_only_covers_the_named_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pkg = {"name": "example", "version": "1.0"}
    monkeypatch.setattr(
        deps, "npm_release", lambda pkg: (datetime.fromisoformat(TOO_NEW), "")
    )
    monkeypatch.setattr(
        deps, "SECURITY_EXCEPTIONS", ("pypi/example@1.0", "npm/example@1.1")
    )
    with pytest.raises(ValueError, match="too new"):
        deps.check(pkg, NOW)
    monkeypatch.setattr(deps, "SECURITY_EXCEPTIONS", ("npm/example@1.0",))
    with pytest.raises(ValueError, match="Missing licence"):
        deps.check(pkg, NOW)


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        ({"license_expression": "Apache-2.0", "license": "MIT"}, "Apache-2.0"),
        ({"license": " ISC "}, "ISC"),
        ({"classifiers": ["License :: OSI Approved :: BSD License"]}, "BSD License"),
        ({"classifiers": ["Topic :: Text Processing"]}, ""),
    ],
)
def test_python_licence(info: dict, expected: str) -> None:
    assert deps.python_licence(info) == expected


@pytest.mark.parametrize("raw", ["", "unknown", "GPL-3.0-only", "BSD License"])
def test_unreviewed_terms_fail(raw: str) -> None:
    with pytest.raises(ValueError, match="licence"):
        deps.licence("pypi/new@1", raw)


def test_python_licence_variants() -> None:
    assert deps.licence("pypi/other@1", "ISC License") == "ISC"
    assert deps.licence("pypi/colorama@0.4.6", "BSD License") == "BSD-3-Clause"


def test_mpl_in_browser_requires_review() -> None:
    assert deps.licence("npm/example@1", "MPL-2.0") == "MPL-2.0"
    with pytest.raises(ValueError, match="source distribution"):
        deps.licence("npm/example@1", "MPL-2.0", bundled=True)


@pytest.mark.parametrize("registry, other", [("npm", "pypi"), ("pypi", "npm")])
@pytest.mark.parametrize("raw", ["", "BSD License"])
def test_reviewed_declaration_is_specific_to_one_release(
    monkeypatch: pytest.MonkeyPatch, registry: str, other: str, raw: str
) -> None:
    key = f"{registry}/example@1"
    monkeypatch.setitem(deps.REVIEWED, (key, raw), "BSD-2-Clause")
    assert deps.licence(key, raw) == "BSD-2-Clause"
    for unreviewed in (
        (f"{other}/example@1", raw),
        (f"{registry}/example@2", raw),
        (key, "unknown"),
    ):
        with pytest.raises(ValueError, match="licence"):
            deps.licence(*unreviewed)


def test_npm_registry_must_match_locked_licence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = {"versions": {"1": {"license": "ISC", "dist": {}}}}
    monkeypatch.setattr(deps, "metadata", lambda url: release)
    pkg = {"name": "example", "version": "1", "license": "MIT"}
    with pytest.raises(ValueError, match="licence"):
        deps.npm_release(pkg)
