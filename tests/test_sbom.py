import pytest

from scripts.sbom import finalize, spdx


def test_preserve_spdx_choice() -> None:
    terms = "Apache-2.0 OR BSD-2-Clause"
    assert spdx(terms) == [{"expression": terms}]


def test_planja_is_published_only_on_pypi() -> None:
    root = {"version": "1.2.3"}
    library = {"type": "library", "purl": "pkg:npm/react@19"}
    font = {
        "type": "file",
        "name": "font.woff2",
        "hashes": [{"alg": "SHA-256", "content": "abc"}],
    }
    browser = {"purl": "pkg:npm/planja@1.2.3", "components": [library, font]}
    bom = {"metadata": {"component": root}, "components": [browser]}

    finalize(bom, "MIT", {"font.woff2": "abc"})
    assert root["purl"] == "pkg:pypi/planja@1.2.3"
    assert "purl" not in browser
    assert library["purl"] == "pkg:npm/react@19"
    assert font["licenses"] == spdx("OFL-1.1")
    with pytest.raises(ValueError, match="Font"):
        finalize(bom, "MIT", {"font.woff2": "different"})
