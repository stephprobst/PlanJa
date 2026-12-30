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

from .agents import prepare_agents
from .export import export_html
from .layout import read_layout
from .model import Invalid, initialize, load_plan, problem, read_status, refresh_schemas
from .server import HOST, PORT, STATIC, create_app

app = typer.Typer(
    help="Explore a local project as a dependency map.",
    add_completion=False,
    no_args_is_help=True,
)
Directory = Annotated[
    Path, typer.Argument(help="Project folder. Defaults to this folder.")
]
Copilot = Annotated[
    bool,
    typer.Option(
        "--copilot",
        help="Include agent guidance and a GitHub Copilot instructions file.",
    ),
]
agents_app = typer.Typer(
    help="Manage project instructions for coding agents.", no_args_is_help=True
)
app.add_typer(agents_app, name="agents")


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
    agents: Annotated[
        bool, typer.Option("--agents", help="Add AGENTS.md and the PlanJa skill.")
    ] = False,
    copilot: Copilot = False,
) -> None:
    """Create a project with example deliverables or an empty plan."""
    with _explain_errors():
        edits = prepare_agents(directory, copilot=copilot) if agents or copilot else []
        initialize(directory, empty)
        for edit in edits:
            edit.save()
        typer.echo(f"Created the project in {directory.resolve()}.")


def _agents(directory: Path, copilot: bool, *, update: bool) -> None:
    with _explain_errors():
        for name in ("config.yaml", "project.yaml"):
            path = directory / name
            if not path.is_file():
                raise Invalid(
                    [problem(path, "Choose an existing PlanJa project folder.")]
                )
        for edit in prepare_agents(directory, copilot=copilot, update=update):
            edit.save()
        typer.echo(f"PlanJa agent instructions are ready in {directory.resolve()}.")


@agents_app.command()
def install(directory: Directory = Path("."), copilot: Copilot = False) -> None:
    """Add instructions and the PlanJa skill to an existing project."""
    _agents(directory, copilot, update=False)


@agents_app.command()
def update(directory: Directory = Path("."), copilot: Copilot = False) -> None:
    """Refresh installed guidance from this version of PlanJa."""
    _agents(directory, copilot, update=True)


@app.command()
def validate(directory: Directory = Path(".")) -> None:
    """Check the plan, settings, layout and project notes without changing files."""
    with _explain_errors():
        _report(load_plan(directory)["diagnostics"])
        read_layout(directory / "layout.yaml")
        read_status(directory)
        typer.echo("No errors found.")


@app.command()
def export(
    output: Annotated[
        Path, typer.Option("--output", "-o", help="HTML file to create or replace.")
    ],
    directory: Directory = Path("."),
) -> None:
    """Save a standalone HTML map with all cards, annotations and project status."""
    with _explain_errors():
        _report(export_html(directory, output))
        typer.echo(f"Saved the map to {output}.")


@app.command()
def schema(directory: Directory = Path(".")) -> None:
    """Refresh editor suggestions without opening the map."""
    with _explain_errors():
        plan = load_plan(directory)
        _report(plan["diagnostics"])
        refresh_schemas(directory, plan)
        typer.echo("Updated editor suggestions.")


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
