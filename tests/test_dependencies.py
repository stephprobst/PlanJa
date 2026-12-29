"""A wheel installation must resolve the runtime versions reviewed in uv.lock."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_wheel_pins_runtime_tree() -> None:
    packages = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    locked = {package["name"]: package for package in packages}
    requirements = locked["planja"]["metadata"]["requires-dist"]
    pinned = {entry["name"] for entry in requirements}
    for entry in requirements:
        package = locked[entry["name"]]
        assert entry["specifier"] == "==" + package["version"]
        # Also cover conditional dependencies, such as colorama on Windows.
        assert {dep["name"] for dep in package.get("dependencies", [])} <= pinned
