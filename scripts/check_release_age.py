"""Check release dates and declared licences before installing any packages."""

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

# For urgent fixes, copy the exact release from the "too new" message.
SECURITY_EXCEPTIONS: tuple[str, ...] = (
    # "pypi example@1.2.3",
    # "npm @scope/example@1.2.3",
)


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


def python_licence(info: dict) -> str:
    # Older releases may only declare a licence in their Trove classifiers.
    for key in ("license_expression", "license"):
        value = (info.get(key) or "").strip()
        if value:
            return value
    return " / ".join(
        item.split(" :: ")[-1]
        for item in sorted(info.get("classifiers", []))
        if item.startswith("License :: ")
    )


def review_licences(packages: list[dict], reviewed: dict) -> list[str]:
    changes = []
    unused = {registry: set(names) for registry, names in reviewed.items()}
    for pkg in packages:
        registry = "pypi" if "source" in pkg else "npm"
        name = pkg["name"]
        unused[registry].discard(name)
        previous = reviewed[registry].get(name)
        current = pkg.get("license")
        if not isinstance(current, str) or not current.strip() or current != previous:
            changes.append(
                f"Review {registry} {name}@{pkg['version']}. "
                f"Approved licence {previous or '(new package)'!r}, "
                f"declared licence {current or '(missing)'!r}."
            )
    for registry, names in unused.items():
        for name in sorted(names):
            changes.append(f"Remove {registry} {name} from the licence list.")
    return changes


def python_upload(pkg: dict) -> datetime:
    if pkg["source"] != {"registry": "https://pypi.org/simple"}:
        raise ValueError("Expected a PyPI package.")
    name = quote(pkg["name"], safe="")
    version = quote(pkg["version"], safe="")
    release = metadata(f"https://pypi.org/pypi/{name}/{version}/json")
    pkg["license"] = python_licence(release.get("info", {}))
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
    published = release["versions"][version]
    dist = published["dist"]
    if published.get("license") != pkg.get("license"):
        raise ValueError("The locked licence does not match the npm registry.")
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
    label = f"{registry} {pkg['name']}@{pkg['version']}"
    try:
        uploaded = python_upload(pkg) if registry == "pypi" else npm_upload(pkg)
        eligible = uploaded + MIN_AGE
        if eligible > now:
            if label not in SECURITY_EXCEPTIONS:
                return f"{label} is too new. Try again at {eligible.isoformat()}."
            print(f"Security exception for {label} until {eligible.isoformat()}.")
    except (OSError, KeyError, ValueError, TypeError) as error:
        return f"Could not verify {label}. {error}"
    return None


if __name__ == "__main__":
    now = datetime.now(UTC)
    packages = locked_packages()
    print(f"Checking {len(packages)} locked packages against PyPI and npm.", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        errors = list(filter(None, pool.map(lambda pkg: check(pkg, now), packages)))
    if errors:
        sys.exit("\n".join(errors))
    reviewed = json.loads((ROOT / "scripts/licences.json").read_bytes())
    changes = review_licences(packages, reviewed)
    if changes:
        sys.exit("\n".join([*changes, "See docs/contributing.md to review licences."]))
    print("All locked packages passed the release age and licence checks.")
