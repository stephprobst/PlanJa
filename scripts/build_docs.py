"""Build the public documentation and roadmap from the repository root."""

import subprocess
from importlib.metadata import version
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


def main() -> None:
    subprocess.run(["planja", "validate", "roadmap"], check=True)
    snippets = Path(".cache/docs")
    snippets.mkdir(parents=True, exist_ok=True)
    (snippets / "release.md").write_text(
        release_note(version("planja")), encoding="utf-8"
    )
    subprocess.run(["zensical", "build", "--strict"], check=True)
    output = Path("site/plan/index.html")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["planja", "export", "roadmap", "-o", output], check=True)


if __name__ == "__main__":
    main()
