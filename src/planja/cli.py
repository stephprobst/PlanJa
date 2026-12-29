"""PlanJa command-line interface."""

import secrets
import time
import webbrowser
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from typing import Annotated

import typer
import uvicorn

from .layout import read_layout
from .model import Invalid, initialize, load_plan, read_status, refresh_schemas
from .server import HOST, PORT, STATIC, create_app

app = typer.Typer(
    help="Explore a local project as a dependency map.",
    add_completion=False,
    no_args_is_help=True,
)
Directory = Annotated[
    Path, typer.Argument(help="Project folder. Defaults to this folder.")
]


def _report(diagnostics: list[dict]) -> None:
    for issue in diagnostics:
        location = issue["file"]
        if issue.get("line"):
            location += f":{issue['line']}"
        if issue.get("field"):
            location += f" ({issue['field']})"
        typer.echo(
            f"{issue['severity'].capitalize()} in {location}. {issue['message']}",
            err=True,
        )


@contextmanager
def _explain_errors() -> Generator[None]:
    try:
        yield
    except Invalid as exc:
        _report(exc.diagnostics)
        raise typer.Exit(1) from exc
    except OSError as exc:
        typer.echo(f"Check the project folder and its permissions. {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def init(
    directory: Directory = Path("."),
    empty: Annotated[
        bool, typer.Option("--empty", help="Start without example deliverables.")
    ] = False,
) -> None:
    """Create the project, settings and editor schemas."""
    with _explain_errors():
        initialize(directory, empty)
        typer.echo(f"Created the project in {directory.resolve()}.")


@app.command()
def validate(directory: Directory = Path(".")) -> None:
    """Check the plan, settings, layout and project notes without changing files."""
    with _explain_errors():
        _report(load_plan(directory)["diagnostics"])
        read_layout(directory / "layout.yaml")
        read_status(directory)
        typer.echo("No errors found.")


@app.command()
def schema(directory: Directory = Path(".")) -> None:
    """Refresh local editor suggestions."""
    with _explain_errors():
        plan = load_plan(directory)
        _report(plan["diagnostics"])
        refresh_schemas(directory, plan)
        typer.echo("Updated both schemas.")


def _open_when_ready(server: uvicorn.Server, url: str, no_browser: bool) -> None:
    while not server.started:
        if server.should_exit:
            return
        time.sleep(0.1)
    if not no_browser and webbrowser.open(url):
        return
    typer.echo("Open this private link in your browser. Keep it to yourself.")
    typer.echo(url)


@app.command()
def run(
    directory: Directory = Path("."),
    port: Annotated[int, typer.Option(min=1, max=65535, help="Local port.")] = PORT,
    no_browser: Annotated[
        bool, typer.Option("--no-browser", help="Start without opening a browser.")
    ] = False,
) -> None:
    """Open the map and watch for saved changes."""
    if not directory.is_dir():
        typer.echo(
            f"Choose an existing project folder. Cannot open {directory}.", err=True
        )
        raise typer.Exit(1)
    if not (STATIC / "index.html").is_file():
        typer.echo(
            "Map files are missing. Reinstall PlanJa or build the frontend.", err=True
        )
        raise typer.Exit(1)

    # A URL fragment reaches the browser without entering HTTP request logs.
    token = secrets.token_urlsafe(32)
    url = f"http://{HOST}:{port}/#session={token}"
    api = create_app(directory, port, token=token, closing=lambda: server.should_exit)
    server = uvicorn.Server(
        uvicorn.Config(
            api,
            host=HOST,
            port=port,
            proxy_headers=False,
            access_log=False,
            log_level="warning",
        )
    )
    typer.echo("Press Ctrl+C to stop PlanJa and expire the private link.")
    Thread(target=_open_when_ready, args=(server, url, no_browser), daemon=True).start()
    server.run()
    if not server.started:
        raise typer.Exit(1)
