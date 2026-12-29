# Contributing to PlanJa

Use the [user guide](docs/user-guide.md) to work with a plan. This guide
covers installation, development and testing.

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
then [try the example](README.md#try-the-example).

To replace an existing installation, rebuild the browser interface and
run `uv tool install --reinstall .` from the repository root.

## Work on the code

Follow the steps above through `npm run build --prefix frontend`. You can skip the tool
installation when working from a checkout. From the repository root, run

```sh
uv sync --locked
uv run --locked planja init .cache/demo
uv run --locked planja run .cache/demo
```

The demo lives in a folder Git ignores. Run `init` only once. After changing
the frontend, run `npm run build --prefix frontend` and reload the browser.
Restart the server after changing Python code.

## Build a package

After building the frontend and running `uv sync --locked`, run

```sh
uv build --no-build-isolation
```

The `dist` folder now contains a source archive and a Python wheel.
The wheel includes the browser interface and pins the Python dependencies.
To install it, use the actual filename from `dist` in the following command.

```sh
uv tool install ./dist/planja-0.1.1-py3-none-any.whl
```

## Run the checks

GitHub Actions builds the frontend and Python package on Linux for pushes
and pull requests to `develop` and `main`. On pull requests it checks new
package versions in `uv.lock` and `frontend/package-lock.json` against
GitHub’s reviewed security advisories. Any matching advisory fails the
check, regardless of severity. Dependabot still monitors existing versions.
Dismissing an alert in the repository does not change this check.

To run the Python checks and update the coverage badge locally, run

```sh
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked ty check
uv run --locked coverage run -m pytest
uv run --locked python scripts/coverage_badge.py
```

The badge measures Python statements in `src/planja`. Include
`.github/coverage.svg` in your commit if the percentage changes.
CI checks it against the test results.

## Update dependencies

Keep all runtime dependency versions in `pyproject.toml` in sync with
`uv.lock`, including indirect dependencies.
Wheel installers use the versions in `pyproject.toml`. Review the licenses
and run `uv run python scripts/notices.py` to update the bundled notices.

Keep the [third-party notices](THIRD_PARTY.md) with copies of PlanJa.

## Submit a change

Run the checks above and open a pull request against `main`. Describe
what changed and how you tested it. For interface changes, include a
screenshot with sample data. Keep private plans and session links out
of reports and screenshots.

[Report security issues privately](SECURITY.md).
