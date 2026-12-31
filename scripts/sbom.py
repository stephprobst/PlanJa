"""Build the production inventory from uv, npm and the packaged viewer."""

import base64
import hashlib
import json
import os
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


def wheel_contents(version: str) -> tuple[str, set[str], dict[str, str]]:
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
        css = b"".join(
            wheel.read(name) for name in wheel.namelist() if name.endswith(".css")
        )
        for name in ("LICENSE", "THIRD_PARTY.md"):
            text = wheel.read(f"planja-{version}.dist-info/licenses/{name}")
            if text != Path(name).read_bytes() or text not in standalone:
                raise ValueError(f"Stale or missing {name} in the viewer.")
    fonts = {}
    for path in Path("frontend/src/excalifont").glob("*.woff2"):
        data = path.read_bytes()
        if base64.b64encode(data) not in css or css not in standalone:
            raise ValueError(f"Missing embedded font {path}.")
        fonts[path.name] = hashlib.sha256(data).hexdigest()
    if not metadata["License-Expression"]:
        raise ValueError("The wheel has no licence expression.")
    return str(metadata["License-Expression"]), pins, fonts


def validate(bom: dict, expected: dict[str, str], fonts: dict[str, str]) -> None:
    packages = set()
    files = {}
    root = bom["metadata"]["component"]
    if not root.get("licenses") or len(bom["components"]) != 2:
        raise ValueError("Missing project terms or component groups.")
    refs = {root["bom-ref"]}
    for group in bom["components"]:
        if group.get("licenses") != root["licenses"] or not group["components"]:
            raise ValueError("Missing group terms or components.")
        refs.add(group["bom-ref"])
        for item in group["components"]:
            if item["type"] == "file":
                files[item["name"]] = next(
                    h["content"] for h in item["hashes"] if h["alg"] == "SHA-256"
                )
                terms = "OFL-1.1"
            else:
                registry = item["purl"].split("/")[0].removeprefix("pkg:")
                key = f"{registry}/{item['name']}@{item['version']}"
                packages.add(key)
                terms = expected[key]
                refs.add(item["bom-ref"])
            if item.get("licenses") != spdx(terms):
                raise ValueError(f"Missing or incorrect licence for {item['name']}.")
    if files != fonts or not fonts:
        raise ValueError("Font inventory differs from the viewer.")
    if packages != expected.keys():
        raise ValueError(
            f"Package inventory differs from the exports. {packages ^ expected.keys()}"
        )
    graph = {edge["ref"]: edge.get("dependsOn", []) for edge in bom["dependencies"]}
    pending = [root["bom-ref"]]
    seen = set()
    while pending:
        ref = pending.pop()
        if ref not in seen:
            seen.add(ref)
            pending.extend(graph.get(ref, []))
    if graph.keys() != refs or seen != refs:
        raise ValueError("Incomplete dependency references.")


def build(work: Path, licences: dict[str, str]) -> Path:
    version = subprocess.check_output(["uv", "version", "--short"], text=True).strip()
    project, pins, fonts = wheel_contents(version)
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
    expected = {}
    for registry, path in (("pypi", python), ("npm", npm)):
        export = json.loads(path.read_bytes())
        export["metadata"]["component"]["licenses"] = spdx(project)
        keys = set()
        for item in export["components"]:
            key = f"{registry}/{item['name']}@{item['version']}"
            keys.add(key)
            expected[key] = licences[key]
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
    bom["metadata"]["component"]["licenses"] = spdx(project)
    for group in bom["components"]:
        for item in group["components"]:
            if item["type"] == "file" and item["name"] in fonts:
                item["licenses"] = spdx("OFL-1.1")
    validate(bom, expected, fonts)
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
