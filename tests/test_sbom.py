"""Check the release inventory against the files used to build PlanJa."""

import tomllib
from pathlib import Path
from urllib.parse import unquote

from scripts import sbom
from scripts.notices import browser_packages


def test_release_inventory() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    bom = sbom.inventory()
    assert bom["bomFormat"] == "CycloneDX"
    assert bom["specVersion"] == "1.5"
    root = bom["metadata"]["component"]
    assert root["purl"] == f"pkg:pypi/planja@{project['version']}"
    packages = {p["purl"]: p for p in bom["components"]}
    assert len(packages) == len(bom["components"])
    assert all(p["licenses"][0]["license"]["id"] for p in packages.values())
    runtime = set()
    for requirement in project["dependencies"]:
        name, version = requirement.split(";")[0].strip().split("==")
        runtime.add(f"{name.replace('.', '-')}@{version}")
    assert {
        p.removeprefix("pkg:pypi/") for p in packages if p.startswith("pkg:pypi/")
    } == runtime
    assert any(p.startswith("pkg:pypi/colorama@") for p in packages)
    assert {
        unquote(p.removeprefix("pkg:npm/"))
        for p in packages
        if p.startswith("pkg:npm/")
    } == {f"{name}@{pkg['version']}" for _, name, pkg in browser_packages()}
    assert any(p.startswith("pkg:npm/%40xyflow/react@") for p in packages)
    assert any(p.startswith("pkg:generic/Excalifont%20Regular@") for p in packages)
    assert bom == sbom.inventory()
