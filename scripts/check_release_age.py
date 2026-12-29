"""Check both lockfiles against the registries before installing any packages."""

import gzip
import json
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

MIN_AGE = timedelta(days=7)
ROOT = Path(__file__).parents[1]

# For urgent fixes only. Review each entry with the lockfile change.
# (registry, name, exact version) -> (UTC upload cutoff, reason or public advisory)
SECURITY_EXCEPTIONS: dict[tuple[str, str, str], tuple[str, str]] = {}


def metadata(url: str) -> dict:
    request = Request(url, headers={"Accept-Encoding": "gzip"})
    attempts = 0
    while True:
        try:
            with urlopen(request, timeout=20) as response:
                data = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return json.loads(data)
        except OSError:
            if attempts == 2:
                raise
            time.sleep(2**attempts)
            attempts += 1


def python_upload(pkg: dict) -> datetime:
    if pkg["source"] != {"registry": "https://pypi.org/simple"}:
        raise ValueError("Expected a PyPI package.")
    name = quote(pkg["name"], safe="")
    version = quote(pkg["version"], safe="")
    release = metadata(f"https://pypi.org/pypi/{name}/{version}/json")
    # Wheels for different platforms may be uploaded on different days.
    files = {"sha256:" + f["digests"]["sha256"]: f for f in release["urls"]}
    artifacts = list(pkg.get("wheels", []))
    if "sdist" in pkg:
        artifacts.append(pkg["sdist"])
    return max(
        datetime.fromisoformat(files[file["hash"]]["upload_time_iso_8601"])
        for file in artifacts
    )


def npm_upload(pkg: dict) -> datetime:
    name = quote(pkg["name"], safe="@")
    release = metadata(f"https://registry.npmjs.org/{name}")
    version = pkg["version"]
    dist = release["versions"][version]["dist"]
    # Bundled dependencies share their parent's archive and integrity hash.
    bundled = pkg.get("inBundle") and "resolved" not in pkg
    if not bundled and (
        pkg["resolved"] != dist["tarball"] or pkg["integrity"] != dist["integrity"]
    ):
        raise ValueError("The locked file does not match the npm registry.")
    return datetime.fromisoformat(release["time"][version])


def locked_packages() -> list[dict]:
    python = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages = [
        pkg
        for pkg in python["package"]
        if not (pkg["name"] == "planja" and pkg["source"] == {"editable": "."})
    ]
    npm = json.loads((ROOT / "frontend/package-lock.json").read_bytes())
    for path, pkg in npm["packages"].items():
        if path:
            pkg.setdefault("name", path.split("node_modules/")[-1])
            packages.append(pkg)
    return packages


def check(pkg: dict, now: datetime) -> str | None:
    registry = "pypi" if "source" in pkg else "npm"
    key = (registry, pkg["name"], pkg["version"])
    label = f"{registry} {pkg['name']}@{pkg['version']}"
    try:
        uploaded = python_upload(pkg) if registry == "pypi" else npm_upload(pkg)
        eligible = uploaded + MIN_AGE
        if eligible <= now:
            return None
        if key in SECURITY_EXCEPTIONS:
            cutoff, reason = SECURITY_EXCEPTIONS[key]
            if reason.strip() and uploaded <= datetime.fromisoformat(cutoff) <= now:
                print(
                    f"Security exception for {label} until {eligible.isoformat()}. {reason}"
                )
                return None
        return f"{label} is too new. Try again at {eligible.isoformat()}."
    except (OSError, KeyError, ValueError, TypeError) as error:
        return f"Could not verify {label}. {error}"


if __name__ == "__main__":
    now = datetime.now(UTC)
    packages = locked_packages()
    print(f"Checking {len(packages)} locked packages against PyPI and npm.", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        errors = list(filter(None, pool.map(lambda pkg: check(pkg, now), packages)))
    if errors:
        sys.exit("\n".join(errors))
    print("All locked packages passed the release age check.")
