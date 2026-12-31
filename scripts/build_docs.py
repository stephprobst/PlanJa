"""Build the public documentation and roadmap from the repository root."""

import argparse
import json
import re
import shutil
import subprocess
from importlib.metadata import distribution, version
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen


def release_note(number: str) -> str:
    name = f"PlanJa {number}"
    try:
        with urlopen(f"https://pypi.org/pypi/planja/{number}/json", timeout=10):
            return (
                f"[{name} is on PyPI](https://pypi.org/project/planja/{number}/). "
                "These development docs may include later changes."
            )
    except OSError as error:
        if isinstance(error, HTTPError) and error.code == 404:
            return f"{name} is in development. This version is not on PyPI yet."
        print(f"Could not check PyPI for {name}. {error}")
        return f"{name} · [Check release status on PyPI](https://pypi.org/project/planja/)."


def planja_notices(markdown: str) -> str:
    # Nest the package headings without editing the fenced licence texts.
    blocks = markdown.removeprefix("# Third-party notices\n").split("```")
    for index in range(0, len(blocks), 2):
        blocks[index] = blocks[index].replace("\n## ", "\n### ")
    return "```".join(blocks)


THEME = Path(__file__).with_name("theme")


def theme_packages(manifest: str) -> dict[str, tuple[str, str]]:
    # Only accept exact npm releases, never URLs or local paths.
    entries = re.findall(
        r"^Package: ((?:@[\w.-]+/)?[\w.-]+)@(\d+\.\d+\.\d+(?:-[\w.-]+)?)\nLicense: (.+)$",
        manifest,
        re.MULTILINE,
    )
    packages = {name: (version, terms) for name, version, terms in entries}
    if not packages or len(packages) != manifest.count("Package:"):
        raise ValueError("Review the Zensical JavaScript manifest.")
    return packages


def theme_text(path: Path, terms: str) -> str:
    files = {
        p.name.lower(): p
        for p in path.iterdir()
        if p.suffix.lower() != ".svg" and p.is_file()
    }
    texts = [
        p.read_text(encoding="utf-8").strip()
        for p in sorted(files.values())
        if p.stem.lower() in {"license", "notice", "copyrightnotice", "copying"}
    ]
    if not texts and "readme.md" in files:
        # Three Clipboard helpers share its MIT notice and credit the author in their README.
        readme = files["readme.md"].read_text(encoding="utf-8")
        if terms == "MIT" and "MIT License" in readme and "© Zeno Rocha" in readme:
            return "MIT © Zeno Rocha. See the Clipboard licence above."
    if not texts or not all(texts):
        raise ValueError(f"Review the missing licence for {path.name}.")
    # The upstream notice links to the 2015 terms. Include the SPDX text as well.
    if any("2015/copyright-software-and-document" in text for text in texts):
        texts.append((THEME / "W3C-20150513.txt").read_text(encoding="utf-8"))
    return "\n\n".join(texts)


def javascript_licences(manifest: str, refresh: bool) -> dict[str, str]:
    declared = theme_packages(manifest)
    dependencies = {name: version for name, (version, _) in declared.items()}
    lock = THEME / "package-lock.json"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        package = {
            "name": "planja-theme",
            "private": True,
            "dependencies": dependencies,
        }
        (root / "package.json").write_text(json.dumps(package), encoding="utf-8")
        local = root / lock.name
        npm = [
            shutil.which("npm") or "npm",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
        ]
        if refresh:
            subprocess.run(
                [*npm, "install", "--package-lock-only", "--min-release-age=7"],
                cwd=root,
                check=True,
            )
        else:
            shutil.copyfile(lock, local)
        packages = json.loads(local.read_bytes())["packages"]
        if packages[""]["dependencies"] != dependencies:
            raise ValueError(
                "Run scripts/build_docs.py --refresh-theme and review the lockfile."
            )
        for name, (release, terms) in declared.items():
            entry = packages[f"node_modules/{name}"]
            if (entry["version"], entry["license"]) != (release, terms):
                raise ValueError(f"Review the theme declaration for {name}.")
        subprocess.run([*npm, "ci"], cwd=root, check=True)
        texts = {}
        for key, entry in packages.items():
            if key:
                name = key.split("node_modules/")[-1]
                texts[f"{name}@{entry['version']}"] = theme_text(
                    root / key, entry["license"]
                )
        if refresh:
            shutil.copyfile(local, lock)
        return texts


def theme_notices(refresh: bool = False) -> str:
    theme = distribution("zensical-ui")
    license_text = theme.read_text("licenses/LICENSE")
    if not license_text or not license_text.strip():
        raise ValueError("The installed Zensical theme has no licence text.")

    templates = theme.locate_file("zensical_ui/templates")
    notices = {f"Zensical UI {theme.version}": license_text}
    manifest = (templates / "assets/javascripts/LICENSE").read_text(encoding="utf-8")
    notices["JavaScript libraries"] = manifest
    notices.update(javascript_licences(manifest, refresh))
    # Both theme stylesheets contain embedded icons. Include every shipped set.
    for folder in sorted((templates / ".icons").iterdir()):
        if folder.is_dir():
            notices[f"{folder.name} icons"] = theme_text(folder, "")
    return "\n\n".join(
        f"### {name}\n\n```text\n{text.rstrip()}\n```" for name, text in notices.items()
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--refresh-theme",
        action="store_true",
        help="Update the npm lock for theme notices",
    )
    args = parser.parse_args()
    subprocess.run(["planja", "validate", "roadmap"], check=True)
    snippets = Path(".cache/docs")
    snippets.mkdir(parents=True, exist_ok=True)
    (snippets / "release.md").write_text(
        release_note(version("planja")), encoding="utf-8"
    )
    planja = Path("THIRD_PARTY.md").read_text(encoding="utf-8")
    (snippets / "planja-notices.md").write_text(
        planja_notices(planja), encoding="utf-8"
    )
    (snippets / "theme-notices.md").write_text(
        theme_notices(args.refresh_theme), encoding="utf-8"
    )
    subprocess.run(["zensical", "build", "--strict"], check=True)
    output = Path("site/plan/index.html")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["planja", "export", "roadmap", "-o", output], check=True)


if __name__ == "__main__":
    main()
