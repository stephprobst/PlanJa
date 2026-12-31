"""Build the production inventory from uv, npm and the packaged viewer."""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
from email.parser import BytesParser
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from scripts.check_release_age import locked_packages, verify


def spdx(value: str) -> list[dict]:
    if " " in value:
        return [{"expression": value}]
    return [{"license": {"id": value}}]


def browser_packages(script: bytes, notices: str) -> set[str]:
    path = Path(".cache/browser.json")
    if not path.is_file():
        raise ValueError(
            "Run npm run build --prefix frontend before building the wheel."
        )
    manifest = json.loads(path.read_bytes())
    bundled = set(manifest["packages"])
    if not bundled or manifest["sha256"] != hashlib.sha256(script).hexdigest():
        raise ValueError(
            "Rebuild the frontend and the wheel. The JavaScript inventory is stale."
        )
    # Each notice names one package in its heading and may list others below it.
    labels = {
        line.split(" ", 1)[1]
        for section in notices.split("```")[::2]
        for line in section.splitlines()
        if line.startswith(("## ", "- "))
    }
    if missing := bundled - labels:
        raise ValueError(
            f"Add notices to THIRD_PARTY.md for {', '.join(sorted(missing))}."
        )
    return bundled


def wheel_contents(version: str) -> tuple[str, set[str], dict[str, str], set[str]]:
    with ZipFile(f"dist/planja-{version}-py3-none-any.whl") as wheel:
        metadata = BytesParser().parsebytes(
            wheel.read(f"planja-{version}.dist-info/METADATA")
        )
        pins = set()
        for raw in metadata.get_all("Requires-Dist", []):
            req = Requirement(raw)
            pins.add(
                f"pypi/{canonicalize_name(req.name)}@{str(req.specifier).removeprefix('==')}"
            )
        standalone = wheel.read("planja/static/standalone.html")
        scripts = [name for name in wheel.namelist() if name.endswith(".js")]
        if len(scripts) != 1:
            raise ValueError("Expected one JavaScript bundle in the wheel.")
        script = wheel.read(scripts[0])
        # Match the escaping in frontend/build.mjs.
        inline = re.sub(b"</script", rb"<\\/script", script, flags=re.IGNORECASE)
        if b'<script type="module">' + inline + b"</script>" not in standalone:
            raise ValueError("The offline viewer has a different JavaScript bundle.")
        css = b"".join(
            wheel.read(name) for name in wheel.namelist() if name.endswith(".css")
        )
        for name in ("LICENSE", "THIRD_PARTY.md"):
            text = wheel.read(f"planja-{version}.dist-info/licenses/{name}")
            if text != Path(name).read_bytes() or text not in standalone:
                raise ValueError(f"Stale or missing {name} in the viewer.")
        bundled = browser_packages(
            script, Path("THIRD_PARTY.md").read_text(encoding="utf-8")
        )
    fonts = {}
    for path in Path("frontend/src/excalifont").glob("*.woff2"):
        data = path.read_bytes()
        if base64.b64encode(data) not in css or css not in standalone:
            raise ValueError(f"Missing embedded font {path}.")
        fonts[path.name] = hashlib.sha256(data).hexdigest()
    if not metadata["License-Expression"]:
        raise ValueError("The wheel has no licence expression.")
    return str(metadata["License-Expression"]), pins, fonts, bundled


def finalize(bom: dict, project: str, fonts: dict[str, str], bundled: set[str]) -> None:
    root = bom["metadata"]["component"]
    root["purl"] = f"pkg:pypi/planja@{root['version']}"
    root["licenses"] = spdx(project)
    files = {}
    npm = set()
    for group in bom["components"]:
        # The private frontend is part of the wheel.
        if group.get("purl") == f"pkg:npm/planja@{root['version']}":
            del group["purl"]
        for item in group["components"]:
            if item.get("purl", "").startswith("pkg:npm/"):
                npm.add(f"{item['name']} {item['version']}")
            if item["type"] == "file" and item["name"] in fonts:
                item["licenses"] = spdx("OFL-1.1")
                files[item["name"]] = next(
                    h["content"] for h in item["hashes"] if h["alg"] == "SHA-256"
                )
    if not fonts or files != fonts:
        raise ValueError("Font inventory differs from the viewer.")
    if missing := bundled - npm:
        raise ValueError(f"The SBOM omits {', '.join(sorted(missing))}.")


def build(work: Path, licences: dict[str, str]) -> Path:
    version = subprocess.check_output(["uv", "version", "--short"], text=True).strip()
    project, pins, fonts, bundled = wheel_contents(version)
    python = work / "python.json"
    npm = work / "npm.json"
    uv_export = ["uv", "export", "--locked", "--no-dev", "--format", "cyclonedx1.5"]
    python.write_bytes(subprocess.check_output(uv_export))
    # npm needs a root version. Set it on a temporary copy.
    frontend = work / "frontend"
    frontend.mkdir()
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(Path("frontend") / name, frontend / name)
    subprocess.run(
        ["npm", "pkg", "set", f"version={version}"], cwd=frontend, check=True
    )
    npm_export = [
        "npm",
        "sbom",
        "--package-lock-only",
        "--omit=dev",
        "--sbom-format=cyclonedx",
    ]
    npm.write_bytes(subprocess.check_output(npm_export, cwd=frontend))
    for registry, path in (("pypi", python), ("npm", npm)):
        export = json.loads(path.read_bytes())
        export["metadata"]["component"]["licenses"] = spdx(project)
        keys = set()
        for item in export["components"]:
            key = f"{registry}/{item['name']}@{item['version']}"
            keys.add(key)
            item["licenses"] = spdx(licences[key])
        if not keys or (registry == "pypi" and pins != keys):
            raise ValueError(
                f"Check the {registry} production export against the wheel."
            )
        path.write_text(json.dumps(export), encoding="utf-8")

    browser = work / "browser.json"
    merged = work / "merged.json"
    # fmt: off
    subprocess.run([
        "cyclonedx", "add", "files", "--input-file", npm, "--output-file", browser,
        "--base-path", "frontend", "--include", "src/excalifont/*.woff2",
    ], check=True)
    subprocess.run([
        "cyclonedx", "merge", "--hierarchical", "--name", "planja", "--version", version,
        "--input-files", python, browser, "--output-version", "v1_5", "--output-file", merged,
    ], check=True)
    # fmt: on
    bom = json.loads(merged.read_bytes())
    finalize(bom, project, fonts, bundled)
    output = Path(f"dist/sbom/planja-{version}.cdx.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(bom, indent=2) + "\n", encoding="utf-8")
    validate_cli = ["cyclonedx", "validate", "--input-file", output]
    subprocess.run(
        [*validate_cli, "--input-version", "v1_5", "--fail-on-errors"], check=True
    )
    return output


if __name__ == "__main__":
    checked = os.getenv("LICENCES")
    licences = json.loads(checked) if checked else verify(locked_packages())
    with TemporaryDirectory() as directory:
        print(build(Path(directory), licences))
