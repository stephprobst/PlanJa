"""Run from the repository root after npm ci --prefix frontend."""

import json
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent

frontend = Path("frontend")
FONT = "Excalifont Regular"
FONT_VERSION = "1.000"
# These build tools can add styles, helpers or polyfills to the browser bundle.
generators = {"tailwindcss", "vite", "esbuild", "rollup"}


def read_license(path: Path, version: str) -> str:
    if json.loads((path / "package.json").read_bytes())["version"] != version:
        raise ValueError(f"Run npm ci to install {path.name} {version}.")
    files = [p for p in path.iterdir() if p.stem.lower() == "license"]
    if len(files) != 1:
        raise ValueError(f"Review the license files in {path}.")
    text = files[0].read_text(encoding="utf-8")
    if path.name in {"vite", "rollup"}:
        # The build tools themselves and their own dependencies stay on disk.
        text = text.split("# Licenses of bundled dependencies")[0]
    return dedent(text).strip()


def browser_packages() -> Iterator[tuple[Path, str, dict]]:
    packages = json.loads((frontend / "package-lock.json").read_bytes())["packages"]
    for key, package in packages.items():
        name = package.get("name", key.split("node_modules/")[-1])
        if not key or (package.get("dev") and name not in generators):
            continue
        yield frontend / key, name, package


def notices() -> str:
    groups: dict[str, list[str]] = defaultdict(list)
    for path, name, package in browser_packages():
        version = package["version"]
        groups[read_license(path, version)].append(f"{name} {version}")

    font_license = frontend / "src/excalifont/LICENSE"
    groups[font_license.read_text(encoding="utf-8").strip()].append(
        f"{FONT} {FONT_VERSION}"
    )

    sections = [
        "# Third-party notices",
        (
            "Keep these notices with copies of PlanJa. They cover the browser dependencies\n"
            "and the tools that can add code or styles to the bundle. Packages with the\n"
            "same notice share an entry. Python dependencies install separately and\n"
            "carry their own licenses."
        ),
        (
            "Lucide provides the icons. Some come from Feather. The PNG exporter uses\n"
            "html-to-image, a fork of [dom-to-image](https://github.com/tsayen/dom-to-image).\n"
            "PlanJa bundles [Excalifont](https://github.com/excalidraw/excalidraw/tree/master/packages/excalidraw/fonts/Excalifont) "
            "for annotations and uses your device fonts elsewhere."
        ),
    ]
    for text, names in groups.items():
        sections.append("## " + names[0])
        if len(names) > 1:
            sections.append(
                "The same notice applies to these packages.\n\n"
                + "\n".join(f"- {name}" for name in names[1:])
            )
        sections.append(f"```text\n{text}\n```")
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    Path("THIRD_PARTY.md").write_text(notices(), encoding="utf-8", newline="\n")
