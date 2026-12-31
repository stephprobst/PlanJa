# Contributing to PlanJa

Use this guide to build, test and change PlanJa. To install the published
version, see [Getting started](getting-started.md).

## Install from source

You need Git, Python 3.12 or later, [uv](https://docs.astral.sh/uv/)
and Node.js 22.12 or later with npm. The browser and documentation
builds use npm.

```sh
git clone https://github.com/stephprobst/PlanJa.git
cd PlanJa
npm ci --ignore-scripts --prefix frontend
npm run build --prefix frontend
uv tool install .
```

The last command installs PlanJa in its own Python environment. If uv
says the tool directory is missing from your PATH, run `uv tool update-shell`
and reopen your terminal. Run `planja --help` to check the installation,
then [try the example](getting-started.md#try-the-example).

To replace an existing installation, rebuild the browser interface and
run `uv tool install --reinstall .` from the repository root.

## Work on the code

Follow the [source installation steps](#install-from-source) up to and
including `npm run build --prefix frontend`. You can skip `uv tool install .`
when working from a checkout. From the repository root, run

```sh
uv sync --locked
uv run --locked planja init .cache/demo
uv run --locked planja run .cache/demo
```

The demo lives in a folder Git ignores. Run `init` only once. After changing
the frontend, run `npm run build --prefix frontend` and reload the browser.
Restart the server after changing Python code.

## Build the documentation

After building the frontend, run these commands from the repository root.

```sh
uv run --locked --group docs python scripts/build_docs.py
python -m http.server --bind 127.0.0.1 --directory site 3000
```

Open [the local site](http://127.0.0.1:3000/). Edit the pages in `docs/`
and the navigation in `zensical.toml`. Run the build again to see changes.
Use the script for local builds. Running `zensical build --clean` directly
clears the shared `.cache/` folder, including any local demo there.

Run `uv run --locked planja run roadmap` to work on the public plan.
Review every card, annotation and any `roadmap/status.md` before you commit.
The export includes them all.

In **Settings → Pages**, select **GitHub Actions** as the source once.
The Documentation workflow checks pull requests and publishes from `main`
after each push and successful PyPI release. Run it manually on `main`
to refresh the release status.

## Build a package

After building the frontend and running `uv sync --locked`, run

```sh
uv build --no-build-isolation
```

The `dist` folder now contains a source archive and a Python wheel.
The wheel includes the browser interface and pins the Python dependencies.
To install it, use the actual filename from `dist` in the following command.

```sh
uv tool install ./dist/planja-0.4.0-py3-none-any.whl
```

## Run the checks

See the [CI workflow](https://github.com/stephprobst/PlanJa/blob/main/.github/workflows/ci.yml) for the commands to run.

## Update dependencies

Wait seven days before using a new Python or npm release. For urgent
security fixes, ask a maintainer to review a temporary exception in
[scripts/check_release_age.py](https://github.com/stephprobst/PlanJa/blob/main/scripts/check_release_age.py) with the
lockfile change. Remove the entry when the wait ends.

Keep all Python runtime versions in `pyproject.toml` in sync with
`uv.lock`, including indirect dependencies. Wheel installers use these pins.

1. Run `python scripts/check_release_age.py`. It checks the locked files,
   release dates and declared licences against PyPI and npm. CI lists
   added versions with their licences and reports removed versions.
2. Review the changed packages, including indirect ones. Compare their
   licence files, notices and bundled code with the previous releases.
   Ask a maintainer to review unfamiliar terms. Record the evidence in the
   pull request. Only add a version-specific exception to
   `scripts/check_release_age.py` when a declaration leaves the terms unclear.
3. Run `npm ci --ignore-scripts --prefix frontend` and
   `npm run build --prefix frontend`. The build regenerates
   [THIRD_PARTY.md](https://github.com/stephprobst/PlanJa/blob/main/THIRD_PARTY.md)
   and embeds it in the standalone viewer. Commit any changes to the file.
   Keep it with copies of PlanJa.
4. If the documentation theme changes its JavaScript dependencies, run
   `uv run --locked --group docs python scripts/build_docs.py --refresh-theme`.
   Review and commit `scripts/theme/package-lock.json`. Normal builds use
   this lock to read npm licence files with install scripts disabled.
   Check the [website notices](third-party.md) for additional bundled code
   or images. The theme lists its direct libraries. npm resolves their
   indirect dependencies, so their versions may differ from the theme build.

## Check the release inventory

After [building the package](#build-a-package), use the CycloneDX CLI
version in CI on Linux and run `uv run --locked python -m scripts.sbom`.
This repeats the registry checks locally. CI reuses the results.

Each GitHub release includes a CycloneDX software bill of materials
(SBOM) from `dist/sbom/`. It covers the Python wheel's runtime dependencies
across platforms, npm's production dependency tree and the embedded
Excalifont files. It can include unused packages. Build tools and the
documentation site have separate notices. PyPI receives the wheel and
source archive.

## Submit a change

If your change affects the roadmap, update `roadmap/project.yaml` in the
same pull request. Run the [checks](#run-the-checks) before submitting.

Open a pull request against `main`. Describe what changed and how you
tested it. For interface changes, include a screenshot with sample data.
Keep private plans and session links out of reports and screenshots.

[Report security issues privately](https://github.com/stephprobst/PlanJa/blob/main/SECURITY.md).
