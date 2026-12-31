"""Check the waiting period without contacting either registry."""

import tomllib
from datetime import UTC, datetime

import pytest

from scripts import check_release_age as age

NOW = datetime(2026, 1, 8, 12, tzinfo=UTC)
CUTOFF = "2026-01-01T12:00:00Z"
TOO_NEW = "2026-01-01T12:00:00.001Z"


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


def test_review_new_changed_and_missing_licences() -> None:
    reviewed = {"npm": {"same": "MIT", "changed": "MIT"}, "pypi": {"same": "ISC"}}
    packages = [
        {"name": "same", "version": "2", "license": "MIT"},
        {"name": "same", "version": "2", "license": "ISC", "source": {}},
        {"name": "new", "version": "1", "license": "MIT"},
        {"name": "changed", "version": "2", "license": "ISC"},
        {"name": "unknown", "version": "1", "source": {}},
    ]
    new, changed, missing = age.review_licences(packages, reviewed)
    assert "npm new@1" in new and "new package" in new
    assert "npm changed@2" in changed and "MIT" in changed and "ISC" in changed
    assert "pypi unknown@1" in missing and "missing" in missing


def test_removed_packages_need_fresh_review_if_they_return() -> None:
    changes = age.review_licences([], {"npm": {"old": "MIT"}, "pypi": {}})
    assert len(changes) == 1 and "npm old" in changes[0]


def test_npm_registry_must_match_locked_licence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = {"versions": {"1": {"license": "ISC", "dist": {}}}}
    monkeypatch.setattr(age, "metadata", lambda url: release)
    pkg = {"name": "example", "version": "1", "license": "MIT"}
    with pytest.raises(ValueError, match="licence"):
        age.npm_upload(pkg)
