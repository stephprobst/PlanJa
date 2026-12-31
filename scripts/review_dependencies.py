"""Check newly locked package versions against GitHub's reviewed advisories."""

import json
import os
import subprocess
import sys
import tomllib
from itertools import batched


def packages(ref: str, path: str) -> set[str]:
    # The first PR adding a lockfile has no dependencies on the base side.
    if not subprocess.check_output(["git", "ls-tree", ref, "--", path]):
        return set()
    data = subprocess.check_output(["git", "show", f"{ref}:{path}"])
    if path == "uv.lock":
        return {
            f"{pkg['name']}@{pkg['version']}"
            for pkg in tomllib.loads(data.decode())["package"]
            if "registry" in pkg["source"]
        }

    result = set()
    for location, pkg in json.loads(data)["packages"].items():
        if location:
            name = pkg.get("name", location.split("node_modules/")[-1])
            result.add(f"{name}@{pkg['version']}")
    return result


def review(base: str) -> bool:
    query = (
        ".[] | select(.withdrawn_at == null) | [.severity, .html_url, .summary] | @tsv"
    )
    passed = True
    licences = json.loads(os.getenv("LICENCES", "{}"))
    for ecosystem, path in [
        ("pip", "uv.lock"),
        ("npm", "frontend/package-lock.json"),
        ("npm", "scripts/theme/package-lock.json"),
    ]:
        previous = packages(base, path)
        current = packages("HEAD", path)
        added = current - previous
        registry = "pypi" if ecosystem == "pip" else "npm"
        for name in sorted(previous - current):
            print(f"Removed {path} {name}")
        for name in sorted(added):
            print(f"Added {path} {name} {licences.get(registry + '/' + name, '')}")
        print(f"Checking {len(added)} new package versions in {path}.", flush=True)
        for group in batched(sorted(added), 25):
            # Let GitHub match version ranges. A failed API call fails the job.
            findings = subprocess.check_output(
                [
                    "gh",
                    "api",
                    "advisories",
                    "--method",
                    "GET",
                    "--paginate",
                    "-f",
                    "type=reviewed",
                    "-f",
                    f"ecosystem={ecosystem}",
                    "-f",
                    "affects=" + ",".join(group),
                    "--jq",
                    query,
                ],
                text=True,
            )
            if findings:
                print(findings, end="")
                passed = False
    return passed


if __name__ == "__main__":
    if not review(sys.argv[1]):
        sys.exit(
            "New package versions have known vulnerabilities. See the advisories above."
        )
