"""Generate the browser notices from the lockfile and Vite module paths."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from textwrap import dedent

from scripts.check_dependencies import npm_packages

frontend = Path("frontend")
# These build tools can add styles, helpers or polyfills to the browser bundle.
generators = {"tailwindcss", "vite", "esbuild", "rollup"}
upstream = {
    "extend": ("jQuery.extend", "jquery.txt"),
    "html-to-image": ("dom-to-image", "dom-to-image.txt"),
}


def read_license(path: Path, version: str) -> str:
    if json.loads((path / "package.json").read_bytes())["version"] != version:
        raise ValueError(f"Run npm ci to install {path.name} {version}.")
    files = sorted(
        p
        for p in path.iterdir()
        if p.stem.lower() in {"license", "notice", "copying", "copyrightnotice"}
    )
    text = "\n\n".join(dedent(p.read_text(encoding="utf-8")).strip() for p in files)
    if not text:
        raise ValueError(f"Missing licence text for {path}.")
    if path.name not in {"vite", "rollup"}:
        return text
    core, _, bundled = text.partition("# Licenses of bundled dependencies")
    if path.name == "rollup":
        return core.strip()

    # Vite emits a helper from the CommonJS plugin into the bundle.
    for section in bundled.split("\n## "):
        heading, _, body = section.partition("\n")
        if "@rollup/plugin-commonjs" not in heading.split(", "):
            continue
        helper = "\n".join(
            line.removeprefix("> ").rstrip()
            for line in body.splitlines()
            if line.startswith(">")
        )
        if "Copyright" in helper and "Permission is hereby granted" in helper:
            return core.strip() + "\n\n@rollup/plugin-commonjs\n\n" + helper
    raise ValueError("Review the CommonJS helper licence in Vite.")


def source_notice(source: str) -> str:
    """Keep full licence headers, including those in vendored browser code."""
    header = re.match(r"\s*(/\*.*?\*/|(?://[^\n]*\n)+)", source, re.DOTALL)
    if not header or not re.search(
        "permission|redistribution", header[1], re.IGNORECASE
    ):
        return ""
    text = header[1].removeprefix("/*").removesuffix("*/")
    return re.sub(r"^(?:\s*\*|//) ?", "", text, flags=re.MULTILINE).strip()


def notices(modules: list[str]) -> str:
    packages = npm_packages((frontend / "package-lock.json").read_bytes())
    root = frontend.resolve()
    headers: dict[str, set[str]] = defaultdict(set)
    for filename in modules:
        path = Path(filename)
        location = path.relative_to(root)
        key = next(
            (p.as_posix() for p in location.parents if p.as_posix() in packages), None
        )
        if not key:
            raise ValueError(f"Untracked browser module {location}.")
        # Tailwind supplies the CSS reset and utilities used by the viewer.
        tailwind_css = packages[key]["name"] == "tailwindcss" and path.suffix == ".css"
        if packages[key].get("dev") and not tailwind_css:
            raise ValueError(
                f"Review the licence for {key}. The viewer includes this development dependency."
            )
        headers[key].add(source_notice(path.read_text(encoding="utf-8")))
    if not headers:
        raise ValueError(
            "Vite reported no bundled npm modules. Check the frontend build."
        )
    groups: dict[str, list[str]] = defaultdict(list)
    for key, package in packages.items():
        name = package["name"]
        if package.get("dev") and name not in generators:
            continue
        version = package["version"]
        text = read_license(frontend / key, version)
        for header in sorted(headers.get(key, set())):
            if header not in text:
                text += "\n\n" + header
        # The ports still contain upstream code, but omit the original credits.
        if name in upstream:
            original, filename = upstream[name]
            terms = (Path(__file__).parent / "licenses" / filename).read_text(
                encoding="utf-8"
            )
            text += f"\n\n{original}\n\n{terms.strip()}"
        groups[text].append(f"{name} {version}")

    font_license = frontend / "src/excalifont/LICENSE"
    font_terms = font_license.read_text(encoding="utf-8").strip()
    if "SIL OPEN FONT LICENSE Version 1.1" not in font_terms:
        raise ValueError("Review the Excalifont licence before building the viewer.")
    groups[font_terms].append("Excalifont Regular")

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
    text = notices(json.load(sys.stdin))
    Path("THIRD_PARTY.md").write_text(text, encoding="utf-8", newline="\n")
