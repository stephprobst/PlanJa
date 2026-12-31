"""Check locked files, release dates and licences against PyPI and npm."""

import gzip
import json
import os
import sys
import time
import tomllib
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

MIN_AGE = timedelta(days=7)
ROOT = Path(__file__).parents[1]

# For urgent fixes, copy the exact release from the "too new" message.
SECURITY_EXCEPTIONS: tuple[str, ...] = (
    # "pypi/example@1.2.3",
    # "npm/@scope/example@1.2.3",
)


def retry_delay(error: HTTPError, default: int) -> float:
    value = error.headers.get("Retry-After", "").strip()
    if value.isdigit():
        return max(default, int(value))
    if value:
        try:
            until = parsedate_to_datetime(value)
            return max(default, (until - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
    return default


def metadata(url: str) -> dict:
    request = Request(url, headers={"Accept-Encoding": "gzip"})
    attempt = 1
    while True:
        delay: float = attempt
        try:
            with urlopen(request, timeout=20) as response:
                data = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return json.loads(data)
        except HTTPError as error:
            error.close()
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 3:
                raise
            delay = retry_delay(error, attempt)
            if delay > 30:
                raise OSError(
                    f"HTTP {error.code}. Retry in {delay:.0f} seconds."
                ) from error
        except (
            OSError,
            IncompleteRead,
            EOFError,
            zlib.error,
            json.JSONDecodeError,
        ) as error:
            if attempt == 3:
                raise OSError(
                    f"Registry request failed after 3 attempts. {error}"
                ) from error
        time.sleep(delay)
        attempt += 1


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


# Review new terms once, regardless of how many packages declare them.
ALLOWED = {
    "0BSD",
    "Apache-2.0",
    "Apache-2.0 OR BSD-2-Clause",
    "BlueOak-1.0.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "MIT",
    "MPL-2.0",
    "PSF-2.0",
}
LEGACY = {
    "MIT License": "MIT",
    "ISC License": "ISC",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}
# Match the exact release and declaration. Use "" for a missing declaration.
REVIEWED = {
    ("pypi/colorama@0.4.6", "BSD License"): "BSD-3-Clause",
    ("pypi/jinja2@3.1.6", "BSD License"): "BSD-3-Clause",
    ("pypi/trove-classifiers@2026.9.21.13", "Apache Software License"): "Apache-2.0",
}


def package_key(pkg: dict) -> str:
    registry = "pypi" if "source" in pkg else "npm"
    return f"{registry}/{pkg['name']}@{pkg['version']}"


def licence(key: str, raw: str, *, dev: bool = False) -> str:
    value = REVIEWED.get((key, raw), raw)
    if not value:
        raise ValueError("Missing licence declaration.")
    if key.startswith("pypi/"):
        value = LEGACY.get(value, value)
    # Shipping MPL code in minified JavaScript needs a source distribution plan.
    if value == "MPL-2.0" and key.startswith("npm/") and not dev:
        raise ValueError(
            "Review source distribution for this MPL-2.0 browser dependency."
        )
    if value not in ALLOWED:
        raise ValueError(f"Review the licence {raw!r}.")
    return value


def python_release(pkg: dict) -> tuple[datetime, str]:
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
    uploaded = max(
        datetime.fromisoformat(files[file["hash"]]["upload_time_iso_8601"])
        for file in artifacts
    )
    return uploaded, python_licence(release.get("info", {}))


def npm_release(pkg: dict) -> tuple[datetime, str]:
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
    raw = str(published.get("license") or "").strip()
    return datetime.fromisoformat(release["time"][version]), raw


def python_packages(data: bytes) -> list[dict]:
    return [
        pkg
        for pkg in tomllib.loads(data.decode())["package"]
        if not (pkg["name"] == "planja" and pkg["source"] == {"editable": "."})
    ]


def npm_packages(data: bytes) -> dict[str, dict]:
    packages = json.loads(data)["packages"]
    packages.pop("", None)  # The frontend itself.
    for path, pkg in packages.items():
        pkg.setdefault("name", path.rsplit("node_modules/", 1)[-1])
    return packages


def locked_packages() -> list[dict]:
    python = python_packages((ROOT / "uv.lock").read_bytes())
    npm = npm_packages((ROOT / "frontend/package-lock.json").read_bytes())
    return [*python, *npm.values()]


def check(pkg: dict, now: datetime) -> str:
    key = package_key(pkg)
    uploaded, raw = python_release(pkg) if "source" in pkg else npm_release(pkg)
    eligible = uploaded + MIN_AGE
    if eligible > now:
        if key not in SECURITY_EXCEPTIONS:
            raise ValueError(
                f"Release is too new. Try again at {eligible.isoformat()}."
            )
        print(f"Security exception for {key} until {eligible.isoformat()}.")
    return licence(key, raw, dev=pkg.get("dev", False))


def verify(packages: list[dict]) -> dict[str, str]:
    now = datetime.now(UTC)
    print(f"Checking {len(packages)} locked packages against PyPI and npm.", flush=True)
    declarations = {}
    errors = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        checks = [(package_key(pkg), pool.submit(check, pkg, now)) for pkg in packages]
        for key, future in checks:
            try:
                declarations[key] = future.result()
            except (OSError, KeyError, ValueError, TypeError) as error:
                errors.append(f"Could not verify {key}. {error}")
    if errors:
        sys.exit("\n".join(errors))
    return declarations


if __name__ == "__main__":
    declarations = verify(locked_packages())
    if output := os.getenv("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as stream:
            print("licences=" + json.dumps(declarations), file=stream)
    print("All locked dependencies passed the checks.")
