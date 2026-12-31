"""Check registry failures, release dates and licences offline."""

import gzip
import tomllib
from datetime import UTC, datetime
from email.message import Message
from http.client import IncompleteRead
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

import pytest

from scripts import check_release_age as age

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
    monkeypatch.setattr(age, "urlopen", Mock(return_value=response))
    sleep = Mock()
    monkeypatch.setattr(age.time, "sleep", sleep)
    assert age.metadata("https://example.org") == {"ok": True}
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
    monkeypatch.setattr(age, "urlopen", request)
    delays = []
    monkeypatch.setattr(age.time, "sleep", delays.append)
    problem = age.check({"name": "example", "version": "1"}, NOW)
    assert problem and "npm example@1" in problem and str(code) in problem
    assert delays == waits
    assert request.call_count == len(waits) + 1


def test_repeated_truncation_fails_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = Mock(side_effect=IncompleteRead(b""))
    monkeypatch.setattr(age, "urlopen", request)
    monkeypatch.setattr(age.time, "sleep", Mock())
    pkg = {"name": "example", "version": "1", "license": "MIT"}
    with pytest.raises(SystemExit, match="npm example@1.*3 attempts"):
        age.verify([pkg])
    assert request.call_count == 3


def test_package_managers_apply_the_wait_when_updating() -> None:
    project = tomllib.loads((age.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["uv"]["exclude-newer"] == "7 days"
    assert (age.ROOT / "frontend/.npmrc").read_text().strip() == "min-release-age=7"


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
    monkeypatch.setattr(age, "metadata", lambda url: {"urls": files})
    assert "too new" in str(age.check(pkg, NOW))
    monkeypatch.setattr(age, "SECURITY_EXCEPTIONS", ("pypi example@1.0",))
    assert age.check(pkg, NOW) is None
    assert "Security exception for pypi example@1.0" in capsys.readouterr().out
    files[1]["upload_time_iso_8601"] = CUTOFF
    assert age.check(pkg, NOW) is None
    assert not capsys.readouterr().out
    files.pop()
    assert "Could not verify" in str(age.check(pkg, NOW))


@pytest.mark.parametrize("bundled", [True, False])
def test_npm_waits_seven_full_days(
    monkeypatch: pytest.MonkeyPatch, bundled: bool
) -> None:
    pkg = {"name": "@scope/example", "version": "1.0.0"}
    if bundled:
        pkg["inBundle"] = True
    else:
        pkg.update(resolved="archive", integrity="sha512:example")
    times = {"1.0.0": TOO_NEW}

    def metadata(url: str) -> dict:
        assert url == "https://registry.npmjs.org/@scope%2Fexample"
        dist = {"tarball": "archive", "integrity": "sha512:example"}
        return {"versions": {"1.0.0": {"dist": dist}}, "time": times}

    monkeypatch.setattr(age, "metadata", metadata)
    assert "too new" in str(age.check(pkg, NOW))
    monkeypatch.setattr(age, "SECURITY_EXCEPTIONS", ("npm @scope/example@1.0.0",))
    assert age.check(pkg, NOW) is None
    if not bundled:
        pkg["integrity"] = "sha512:wrong"
        assert "Could not verify" in str(age.check(pkg, NOW))
        pkg["integrity"] = "sha512:example"
    times["1.0.0"] = CUTOFF
    assert age.check(pkg, NOW) is None
    times.clear()
    assert "Could not verify" in str(age.check(pkg, NOW))


def test_exception_only_covers_the_named_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(age, "npm_upload", lambda pkg: datetime.fromisoformat(TOO_NEW))
    monkeypatch.setattr(
        age, "SECURITY_EXCEPTIONS", ("pypi example@1.0", "npm example@1.1")
    )
    assert "too new" in str(age.check({"name": "example", "version": "1.0"}, NOW))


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
    assert age.python_licence(info) == expected


@pytest.mark.parametrize("raw", [None, "", "unknown", "GPL-3.0-only", "BSD License"])
def test_unreviewed_terms_fail(raw: str | None) -> None:
    with pytest.raises(ValueError, match="licence"):
        age.licence({"source": {}, "name": "new", "version": "1", "license": raw})


def test_licences_follow_terms_and_only_override_reviewed_releases() -> None:
    assert age.licence({"name": "example", "version": "1", "license": "MIT"}) == "MIT"
    assert (
        age.licence(
            {"source": {}, "name": "other", "version": "1", "license": "ISC License"}
        )
        == "ISC"
    )
    pkg = {
        "source": {},
        "name": "colorama",
        "version": "0.4.6",
        "license": "BSD License",
    }
    assert age.licence(pkg) == "BSD-3-Clause"
    with pytest.raises(ValueError, match="Review"):
        age.licence({**pkg, "version": "2"})


@pytest.mark.parametrize("registry", ["npm", "pypi"])
@pytest.mark.parametrize("raw", [None, "BSD License"])
def test_reviewed_declaration_is_specific_to_one_release(
    monkeypatch: pytest.MonkeyPatch, registry: str, raw: str | None
) -> None:
    monkeypatch.setitem(
        age.REVIEWED, (f"{registry}/example@1", raw or ""), "BSD-2-Clause"
    )
    npm = {"name": "example", "version": "1", "license": raw}
    python = {**npm, "source": {}}
    pkg, other = (npm, python) if registry == "npm" else (python, npm)
    assert age.licence(pkg) == "BSD-2-Clause"
    for unreviewed in (other, {**pkg, "version": "2"}, {**pkg, "license": "unknown"}):
        with pytest.raises(ValueError, match="licence"):
            age.licence(unreviewed)


def test_npm_registry_must_match_locked_licence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = {"versions": {"1": {"license": "ISC", "dist": {}}}}
    monkeypatch.setattr(age, "metadata", lambda url: release)
    pkg = {"name": "example", "version": "1", "license": "MIT"}
    with pytest.raises(ValueError, match="licence"):
        age.npm_upload(pkg)
