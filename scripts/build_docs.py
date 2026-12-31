"""Build the public documentation and roadmap from the repository root."""

import re
import subprocess
from importlib.metadata import distribution, version
from pathlib import Path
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


THEME_LICENCES = Path(__file__).with_name("theme_licences")


def javascript_licences(manifest: str) -> dict[str, str]:
    # Zensical lists these libraries and their copyright holders, but omits the terms.
    reviewed = {
        "clipboard@2.0.11": "MIT",
        "escape-html@1.0.3": "MIT",
        "focus-visible@5.2.1": "W3C",
        "rxjs@7.8.2": "Apache-2.0",
    }
    packages = re.findall(r"^Package: (.+)$", manifest, re.MULTILINE)
    declared = re.findall(r"^Package: (.+)\nLicense: (.+)$", manifest, re.MULTILINE)
    if len(packages) != len(reviewed) or dict(declared) != reviewed:
        raise ValueError(
            "Review the JavaScript licences in the Zensical theme. "
            f"Expected {reviewed}, found {declared}."
        )
    texts = {}
    for package in reviewed:
        path = THEME_LICENCES / f"{package}.txt"
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"Missing licence text for {package}.")
        texts[package] = text
    return texts


def theme_notices() -> str:
    theme = distribution("zensical-ui")
    license_text = theme.read_text("licenses/LICENSE")
    if not license_text or not license_text.strip():
        raise ValueError("The installed Zensical theme has no licence text.")

    templates = theme.locate_file("zensical_ui/templates")
    notices = {f"Zensical UI {theme.version}": license_text}
    for name, path in {
        "JavaScript libraries": "assets/javascripts/LICENSE",
        "Lucide icons": ".icons/lucide/LICENSE",
        "Font Awesome icons": ".icons/fontawesome/LICENSE.txt",
    }.items():
        text = (templates / path).read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Missing licence text for {name}.")
        notices[name] = text
        if name == "JavaScript libraries":
            notices.update(javascript_licences(text))
    return "\n\n".join(
        f"### {name}\n\n```text\n{text.rstrip()}\n```" for name, text in notices.items()
    )


def main() -> None:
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
    (snippets / "theme-notices.md").write_text(theme_notices(), encoding="utf-8")
    subprocess.run(["zensical", "build", "--strict"], check=True)
    output = Path("site/plan/index.html")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["planja", "export", "roadmap", "-o", output], check=True)


if __name__ == "__main__":
    main()
