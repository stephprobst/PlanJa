"""Check the files we distribute, including builds in a folder with local plans."""

import shutil
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest
from hatchling.build import build_sdist, build_wheel

ROOT = Path(__file__).parents[1]


def test_package_contents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / ".cache" / "checkout"
    project.mkdir(parents=True)
    monkeypatch.chdir(project)
    for name in (
        "pyproject.toml",
        ".gitignore",
        "README.md",
        "LICENSE",
        "THIRD_PARTY.md",
    ):
        shutil.copyfile(ROOT / name, name)

    examples = {"examples/config.yaml", "examples/project.yaml"}
    app = {
        "planja/__init__.py",
        "planja/cli.py",
        "planja/config.schema.json",
        "planja/resources/agents/AGENTS.md",
        "planja/resources/agents/SKILL.md",
        "planja/static/index.html",
        "planja/static/standalone.html",
        "planja/static/assets/index-example.js",
        "planja/static/assets/index-example.css",
    }
    source = (
        {"src/" + name for name in app}
        | examples
        | {"frontend/src/map.tsx", "frontend/build.mjs"}
        | {
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "scripts/licenses").glob("*.txt")
        }
    )
    private = {
        ".env",
        ".coverage",
        "notes.md",
        "demo/project.yaml",
        "demo/status.md",
        "examples/status.md",
        "THIRD_PARTY-draft.md",
        "src/planja/.env",
        "src/planja/resources/agents/notes.md",
        "src/planja/static/notes.md",
    }
    for name in source | private:
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test file")

    out = tmp_path / "dist"
    with tarfile.open(out / build_sdist(str(out))) as archive:
        files = {name.split("/", 1)[1] for name in archive.getnames()}
        assert source | {"LICENSE", "THIRD_PARTY.md"} <= files
        assert files.isdisjoint(private)
        for name in ("LICENSE", "THIRD_PARTY.md"):
            member = next(m for m in archive if m.name.endswith("/" + name))
            source_file = archive.extractfile(member)
            assert source_file and source_file.read() == Path(name).read_bytes()

    with ZipFile(out / build_wheel(str(out))) as wheel:
        files = set(wheel.namelist())
        assert {name for name in files if name.startswith("planja/")} == app | {
            "planja/" + name for name in examples
        }
        metadata = next(name for name in files if name.endswith(".dist-info/METADATA"))
        assert (
            b"License-Expression: MIT AND ISC AND BSD-3-Clause AND OFL-1.1"
            in wheel.read(metadata)
        )
        licenses = {
            name.split("/licenses/")[1]: wheel.read(name)
            for name in files
            if "/licenses/" in name
        }
        assert licenses == {
            name: Path(name).read_bytes() for name in ("LICENSE", "THIRD_PARTY.md")
        }

    Path("src/planja/static/index.html").unlink()
    for build in (build_sdist, build_wheel):
        with pytest.raises(FileNotFoundError, match="index.html"):
            build(str(out))
