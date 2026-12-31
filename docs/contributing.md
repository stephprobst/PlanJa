# Contributing to PlanJa

Use this guide to build, test and change PlanJa. To install the published
version, see [Getting started](getting-started.md).

## Install from source

You need Git, Python 3.12 or later, [uv](https://docs.astral.sh/uv/)
and Node.js 22.12 or later with npm. You only need Node.js to build
the browser interface.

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

Wait seven days before using a new Python or npm release, except for
[urgent security fixes](#urgent-security-fixes). Match all Python runtime
versions in `pyproject.toml` to `uv.lock`, including indirect dependencies.
The wheel pins these versions and includes the viewer. Users get fixes
when they install a PlanJa release that includes them.

1. Run `python scripts/check_dependencies.py` to check package files,
   release dates and licences against PyPI and npm. CI lists added versions
   with their licences and reports removed versions.
2. Run `npm ci --ignore-scripts --prefix frontend` and
   `npm run build --prefix frontend`. The build updates
   [THIRD_PARTY.md](https://github.com/stephprobst/PlanJa/blob/main/THIRD_PARTY.md)
   and embeds it in the viewer. Keep the notices with copies of PlanJa.
3. Review changes to licences and notices, including indirect dependencies
   and any code, fonts or other assets you start distributing. Investigate
   missing or conflicting credits. Ask a maintainer about unfamiliar terms.
   Commit the notices and record significant findings in the pull request.

For missing or unclear declarations, check that release’s licence before
adding it to `REVIEWED` in `scripts/check_dependencies.py`. Use the package
ID from CI and the original declaration. Use `""` for a missing declaration.

When `zensical-ui` changes, review the theme’s JavaScript and bundled notices.
Update the [additional notices](third-party.md) and version in
`docs/third-party.md`. Remove terms the theme now supplies and
[build the site](#build-the-documentation) to check the result.

### Urgent security fixes

If a vulnerability affects PlanJa, ask a maintainer to review the exception
and lockfile change together. The exception only skips the seven-day wait.

1. Copy the package ID from the “too new” error into `SECURITY_EXCEPTIONS` in
   [scripts/check_dependencies.py](https://github.com/stephprobst/PlanJa/blob/main/scripts/check_dependencies.py).
2. Override the wait locally. Keep the CI settings in place.

    - **Python** — Add the package to `exclude-newer-package` under `[tool.uv]`
      in `pyproject.toml`, for example `exclude-newer-package = { starlette = false }`.
      Update the version pin and run `uv lock`.
    - **npm** — Specify the exact version and add `--min-release-age=0` to
      that one `npm install` command. Leave `frontend/.npmrc` unchanged.

3. After seven days, remove the entry from `SECURITY_EXCEPTIONS`. For Python,
   also remove the override and run `uv lock` again. Otherwise future versions
   of that package will skip uv’s wait.

## Check the release inventory

After [building the package](#build-a-package), use the CycloneDX CLI
version in CI on Linux and run `uv run --locked python -m scripts.sbom`.
This repeats the registry checks locally. CI reuses the results.

Each GitHub release includes a CycloneDX software bill of materials
(SBOM) from `dist/sbom/`. It covers the wheel’s Python dependencies across
platforms, npm’s production export and the embedded Excalifont files.
The npm export can include unused packages and omit type definitions.
The release check verifies that each npm package contributing JavaScript
to the viewer appears in both the notices and the SBOM.
If a development dependency enters the viewer, review its terms and move
it to production dependencies or remove the import. PyPI receives the
wheel and source archive.

## Submit a change

If your change affects the roadmap, update `roadmap/project.yaml` in the
same pull request. Run the [checks](#run-the-checks) before submitting.

Open a pull request against `main`. Describe what changed and how you
tested it. For interface changes, include a screenshot with sample data.
Keep private plans and session links out of reports and screenshots.

[Report security issues privately](https://github.com/stephprobst/PlanJa/blob/main/SECURITY.md).
