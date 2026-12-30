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
uv tool install ./dist/planja-0.4.0-py3-none-any.whl
```

## Run the checks

See the [CI workflow](.github/workflows/ci.yml) for the commands to run.

## Update dependencies

Wait seven days before using a new Python or npm release. For urgent
security fixes, ask a maintainer to review a temporary exception in
[scripts/check_release_age.py](scripts/check_release_age.py) with the
lockfile change. Remove the entry when the wait ends.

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
