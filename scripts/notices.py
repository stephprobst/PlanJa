"""Generate the browser notices from the lockfile and Vite module paths."""

import json
import re
import sys
import tomllib
from base64 import b64encode
from collections import defaultdict
from pathlib import Path
from textwrap import dedent

from scripts.check_dependencies import licence, npm_packages, package_key

frontend = Path("frontend")
# These tools can inject helpers without a module path. Tailwind appears in Vite's CSS inputs.
generators = {"node_modules/vite", "node_modules/esbuild", "node_modules/rollup"}
# These packages include full notices in their source as well as the root licence.
header_licences = {"@dagrejs/graphlib": "BSD-3-Clause", "vfile": "MIT"}
edit_map = ("markdown-rs", "markdown-rs.txt")
upstream = {
    "extend": ("jQuery.extend", "jquery.txt"),
    "html-to-image": ("dom-to-image", "dom-to-image.txt"),
    "micromark-util-edit-map": edit_map,
    "micromark-extension-gfm-table": edit_map,
}


def read_license(path: Path, package: dict) -> str:
    installed = json.loads((path / "package.json").read_bytes())
    if installed["version"] != package["version"]:
        raise ValueError(f"Run npm ci to install {path.name} {package['version']}.")
    if installed.get("license") != package.get("license"):
        raise ValueError(f"The installed licence for {path} differs from the lockfile.")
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


def check_assets(css: str) -> None:
    """Vite can inline a CSS asset without listing its source as a module."""
    fonts = frontend / "src/excalifont"
    approved = {
        "latin",
        "latin-ext",
        "greek",
        "cyrillic",
        "cyrillic-ext",
        "symbols",
        "accents",
    }
    if {p.stem for p in fonts.glob("*.woff2")} != approved:
        raise ValueError("Review the Excalifont files in the source archive.")
    expected = {
        "data:font/woff2;base64,"
        + b64encode((fonts / f"{name}.woff2").read_bytes()).decode()
        for name in approved
    }
    # The offline viewer only uses these embedded fonts. Check the final bytes,
    # including URLs that came from nested imports or a package's stylesheet.
    urls = re.findall(
        r"""url\(\s*(['"]?)(.*?)\1\s*\)""", css, re.IGNORECASE | re.DOTALL
    )
    for _, url in urls:
        if url not in expected:
            raise ValueError(f"Review the licence for the CSS asset {url[:80]}.")
    if re.search(r"@import\b|image-set\(", css, re.IGNORECASE):
        raise ValueError("Review the external styles or images in the viewer.")
    if expected != {url for _, url in urls}:
        raise ValueError("The viewer is missing an Excalifont file.")


def browser_modules(
    modules: list[str], packages: dict[str, dict]
) -> dict[str, set[str]]:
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
    return headers


def check_licences(packages: list[dict], declared: str) -> None:
    """The release declaration doubles as the list of approved terms."""
    required = {"MIT", "OFL-1.1"}  # PlanJa and Excalifont
    approved = set(declared.split(" AND "))
    for package in packages:
        key = package_key(package)
        terms = licence(key, package.get("license") or "", bundled=True)
        if terms not in approved or " OR " in terms:
            raise ValueError(
                f"Review {terms} for {key} before including it in the viewer. "
                "Check project.license in pyproject.toml."
            )
        required.add(terms)
        if extra := header_licences.get(package["name"]):
            required.add(extra)
    if required != approved:
        raise ValueError(
            "Check project.license in pyproject.toml. The release needs "
            + " AND ".join(sorted(required))
        )


def notices(modules: list[str], css: str) -> str:
    packages = npm_packages((frontend / "package-lock.json").read_bytes())
    headers = browser_modules(modules, packages)
    check_assets(css)
    bundled = sorted(headers.keys() | generators)
    for key in generators:
        if key not in packages:
            raise ValueError(
                f"Review the build tools. The lockfile no longer lists {key}."
            )
    with Path("pyproject.toml").open("rb") as file:
        declared = tomllib.load(file)["project"]["license"]
    check_licences([packages[key] for key in bundled], declared)
    groups: dict[str, list[str]] = defaultdict(list)
    for key in bundled:
        package = packages[key]
        name = package["name"]
        version = package["version"]
        text = read_license(frontend / key, package)
        for header in sorted(headers.get(key, set())):
            if header in text:
                continue
            if name not in header_licences:
                raise ValueError(
                    f"Review the additional licence in {key} and update header_licences."
                )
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
    text = notices(**json.load(sys.stdin.buffer))
    Path("THIRD_PARTY.md").write_text(text, encoding="utf-8", newline="\n")
