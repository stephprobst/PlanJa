"""A valid CycloneDX document can still omit packages, terms or assets."""

import pytest

from scripts.sbom import spdx, validate


def test_preserve_spdx_choice() -> None:
    terms = "Apache-2.0 OR BSD-2-Clause"
    assert spdx(terms) == [{"expression": terms}]


@pytest.mark.parametrize("missing", ["licence", "package", "font", "hash", "link"])
def test_reject_incomplete_inventory(missing: str) -> None:
    def component(name: str) -> dict:
        return {"name": name, "bom-ref": name, "licenses": spdx("MIT")}

    def package(name: str, registry: str) -> dict:
        return dict(
            component(name),
            type="library",
            version="1",
            purl=f"pkg:{registry}/{name}@1",
        )

    python = package("api", "pypi")
    browser = package("ui", "npm")
    font = {
        "type": "file",
        "name": "font.woff2",
        "licenses": spdx("OFL-1.1"),
        "hashes": [{"alg": "SHA-256", "content": "abc"}],
    }
    backend = [python]
    frontend = [browser, font]
    graph = {
        "app": ["python", "browser"],
        "python": ["api"],
        "browser": ["ui"],
        "api": [],
        "ui": [],
    }
    bom = {
        "metadata": {"component": component("app")},
        "components": [
            dict(component("python"), components=backend),
            dict(component("browser"), components=frontend),
        ],
        "dependencies": [
            {"ref": ref, "dependsOn": deps} for ref, deps in graph.items()
        ],
    }
    expected = {"pypi/api@1": "MIT", "npm/ui@1": "MIT"}
    fonts = {"font.woff2": "abc"}
    validate(bom, expected, fonts)
    if missing == "licence":
        del python["licenses"]
    elif missing == "package":
        frontend.remove(browser)
    elif missing == "font":
        frontend.remove(font)
    elif missing == "hash":
        fonts["font.woff2"] = "different"
    else:
        graph["browser"].clear()
    with pytest.raises(ValueError):
        validate(bom, expected, fonts)
