"""Build the public documentation and roadmap from the repository root."""

import re
import subprocess
from collections import Counter
from html import unescape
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


def theme_notices() -> str:
    theme = distribution("zensical-ui")
    license_text = theme.read_text("licenses/LICENSE")
    if not license_text or not license_text.strip():
        raise ValueError("The installed Zensical theme has no licence text.")

    templates = theme.locate_file("zensical_ui/templates")
    notices = {f"Zensical UI {theme.version}": license_text}
    notices["JavaScript libraries"] = (
        templates / "assets/javascripts/LICENSE"
    ).read_text(encoding="utf-8")
    # Both stylesheets embed icons. Include the notices for every bundled set.
    for folder in sorted((templates / ".icons").iterdir()):
        if folder.is_dir():
            notices[f"{folder.name} icons"] = "\n\n".join(
                path.read_text(encoding="utf-8")
                for path in sorted(folder.glob("LICENSE*"))
                if path.suffix != ".svg"
            )
    for name, text in notices.items():
        if not text.strip():
            raise ValueError(f"The Zensical theme has no notice for {name}.")
    return "\n\n".join(
        f"### {name}\n\n```text\n{text.rstrip()}\n```" for name, text in notices.items()
    )


def check_site_notices(page: str, theme_version: str, expected: list[str]) -> None:
    if f"(Zensical UI {theme_version})" not in page:
        raise ValueError(
            f"Review the JavaScript notices in docs/third-party.md for Zensical UI {theme_version}."
        )
    # Compare each complete notice after removing syntax highlighting.
    rendered = Counter(
        unescape(re.sub(r"<[^>]+>", "", block)).strip()
        for block in re.findall(r"<pre[^>]*>(.*?)</pre>", page, re.DOTALL)
    )
    for text in expected:
        notice = text.strip()
        if not notice or not rendered[notice]:
            raise ValueError(
                f"Missing or incomplete licence on the site. Check {notice[:70]!r}."
            )
        rendered[notice] -= 1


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
    theme = theme_notices()
    (snippets / "theme-notices.md").write_text(theme, encoding="utf-8")
    expected = re.findall(r"```text\n(.*?)\n```", planja + theme, re.DOTALL)
    expected.extend(
        path.read_text(encoding="utf-8")
        for path in Path("scripts/licenses/theme").glob("*.txt")
    )
    subprocess.run(["zensical", "build", "--strict"], check=True)
    check_site_notices(
        Path("site/third-party/index.html").read_text(encoding="utf-8"),
        version("zensical-ui"),
        expected,
    )
    output = Path("site/plan/index.html")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["planja", "export", "roadmap", "-o", output], check=True)


if __name__ == "__main__":
    main()
