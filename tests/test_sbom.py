import hashlib
import json
from pathlib import Path

import pytest

from scripts.sbom import browser_packages, finalize, spdx


def test_preserve_spdx_choice() -> None:
    terms = "Apache-2.0 OR BSD-2-Clause"
    assert spdx(terms) == [{"expression": terms}]


def test_browser_packages_match_code_and_grouped_notices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    script = b"viewer"
    bundled = ["react 19", "@scope/lib 2"]
    manifest = {"sha256": hashlib.sha256(script).hexdigest(), "packages": bundled}
    Path(".cache").mkdir()
    Path(".cache/browser.json").write_text(json.dumps(manifest))
    notices = "## react 19\n\n- @scope/lib 2\n\n```text\nMIT\n```"
    assert browser_packages(script, notices) == set(bundled)
    with pytest.raises(ValueError, match="stale"):
        browser_packages(b"old", notices)
    with pytest.raises(ValueError, match="@scope/lib 2"):
        browser_packages(
            script, "## react 19\n- @scope/lib 20\n```text\n- @scope/lib 2\n```"
        )


def test_planja_is_published_only_on_pypi() -> None:
    root = {"version": "1.2.3"}
    library = {
        "type": "library",
        "purl": "pkg:npm/react@19",
        "name": "react",
        "version": "19",
    }
    font = {
        "type": "file",
        "name": "font.woff2",
        "hashes": [{"alg": "SHA-256", "content": "abc"}],
    }
    browser = {"purl": "pkg:npm/planja@1.2.3", "components": [library, font]}
    bom = {"metadata": {"component": root}, "components": [browser]}

    finalize(bom, "MIT", {"font.woff2": "abc"}, {"react 19"})
    assert root["purl"] == "pkg:pypi/planja@1.2.3"
    assert "purl" not in browser
    assert library["purl"] == "pkg:npm/react@19"
    assert font["licenses"] == spdx("OFL-1.1")
    with pytest.raises(ValueError, match="Font"):
        finalize(bom, "MIT", {"font.woff2": "different"}, {"react 19"})
    with pytest.raises(ValueError, match="SBOM.*react 18"):
        finalize(bom, "MIT", {"font.woff2": "abc"}, {"react 18"})
