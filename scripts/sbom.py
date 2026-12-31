"""Build a CycloneDX inventory for the released package from the checked lockfiles."""

import json
import tomllib
from pathlib import Path
from urllib.parse import quote

from scripts.notices import FONT, FONT_VERSION, browser_packages


def component(registry: str, name: str, version: str, licence: str) -> dict:
    # Keep the namespace separate in CycloneDX and encode the @ in scoped npm URLs.
    group, _, short_name = name.rpartition("/")
    purl = f"pkg:{registry}/{quote(name)}@{quote(version, safe='')}"
    entry = {
        "type": "library",
        "name": short_name,
        "version": version,
        "purl": purl,
        "bom-ref": purl,
        "licenses": [{"license": {"id": licence}}],
    }
    if group:
        entry["group"] = group
    return entry


def inventory() -> dict:
    reviewed = json.loads(Path("scripts/licences.json").read_bytes())
    lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
    packages = {p["name"]: p for p in lock["package"]}
    project = packages["planja"]
    metadata = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    root = component("pypi", project["name"], project["version"], metadata["license"])
    root["type"] = "application"
    components = {}
    # PlanJa pins its whole runtime tree, including Windows-only dependencies.
    for dep in project["dependencies"]:
        name = dep["name"]
        licence = reviewed["pypi"][name]
        # These older distributions use classifiers instead of SPDX identifiers.
        if name == "colorama" and licence == "BSD License":
            licence = "BSD-3-Clause"
        licence = {"MIT License": "MIT", "ISC License": "ISC"}.get(licence, licence)
        entry = component("pypi", name, packages[name]["version"], licence)
        components[entry["purl"]] = entry

    for _, name, pkg in browser_packages():
        if reviewed["npm"][name] != pkg["license"]:
            raise ValueError(f"Review the licence for {name}.")
        entry = component("npm", name, pkg["version"], pkg["license"])
        if name == "lucide-react" and pkg["license"] == "ISC":
            # The upstream licence also covers parts of Feather under MIT.
            entry["licenses"].append({"license": {"id": "MIT"}})
        components[entry["purl"]] = entry

    font = component("generic", FONT, FONT_VERSION, "OFL-1.1")
    font["type"] = "file"
    components[font["purl"]] = font
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"component": root},
        "components": [components[key] for key in sorted(components)],
    }


if __name__ == "__main__":
    bom = inventory()
    version = bom["metadata"]["component"]["version"]
    output = Path(f"dist/sbom/planja-{version}.cdx.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(bom, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(bom['components'])} components to {output}.")
