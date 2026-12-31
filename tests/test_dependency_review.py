"""Check the pull request policy without making network calls."""

import subprocess

import pytest

from scripts import review_dependencies


@pytest.mark.parametrize("finding", ["", "high\thttps://github.com/advisories/example"])
def test_review_only_checks_added_versions(
    monkeypatch: pytest.MonkeyPatch, finding: str
):
    queries = []

    def command(args: list[str], **kwargs):
        if args[0] == "gh":
            queries.append([arg for arg in args if arg.startswith("affects=")])
            return finding
        if args[1] == "ls-tree":
            # The target branch has no npm lockfile yet.
            return b"" if args[-1].endswith(".json") and args[2] == "base" else b"file"
        if args[-1].endswith(".json"):
            if "scripts/theme/" in args[-1]:
                return b'{"packages":{"node_modules/helper":{"version":"1.0.0"}}}'
            return b'{"packages":{"":{}, "node_modules/@org/name":{"version":"2.0.0"}}}'
        version = "1.0" if args[-1].startswith("base:") else "2.0"
        return f"""
            [[package]]
            name = "same"
            version = "1.0"
            source = {{ registry = "pypi" }}
            [[package]]
            name = "updated"
            version = "{version}"
            source = {{ registry = "pypi" }}
        """.encode()

    monkeypatch.setattr(subprocess, "check_output", command)
    assert review_dependencies.review("base") is (not finding)
    assert queries == [
        ["affects=updated@2.0"],
        ["affects=@org/name@2.0.0"],
        ["affects=helper@1.0.0"],
    ]
