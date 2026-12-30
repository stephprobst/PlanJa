"""Serve one project and notify browsers after local edits."""

import asyncio
import hashlib
import logging
import secrets
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from watchfiles import awatch

from .history import PLAN_FILES, WATCHED, History, Unavailable
from .layout import (
    Conflict,
    Layout,
    LayoutChange,
    canonical,
    read_layout,
    save_layout,
)
from .model import Invalid, Unreadable, load_plan, problem, read_status, refresh_schemas

logger = logging.getLogger(__name__)
PORT = 8765
HOST = "127.0.0.1"
STATIC = Path(__file__).with_name("static")


class Project:
    """Keep the last usable plan and layout independently."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()
        self.history = History(self.directory)
        self.key = hashlib.sha256(bytes(self.directory)).hexdigest()
        self.path = self.directory / "layout.yaml"
        self.plan: dict = {"config": None, "cards": [], "edges": []}
        self.ids: dict[str, str] = {}
        self.layout = Layout()
        self.revision = ""
        self.plan_issues: list[dict] = []
        self.layout_issues: list[dict] = []
        self.status: str | None = None
        self.status_issues: list[dict] = []
        self.retry_files: set[str] = set()
        self.lock = Lock()

    def _refresh_plan(self) -> None:
        try:
            self.plan = load_plan(self.directory)
            self.ids = {c["id"].lower(): c["id"] for c in self.plan["cards"]}
            self.plan_issues = list(self.plan["diagnostics"])
        except Invalid as exc:
            self.plan_issues = exc.diagnostics
            if isinstance(exc, Unreadable):
                self.retry_files.update(PLAN_FILES)
            return
        try:
            skipped = refresh_schemas(
                self.directory, self.plan, tracked=self.history.tracked_files
            )
            for name in sorted(skipped):
                issue = problem(
                    self.directory / name,
                    "Git tracks this schema. Run 'planja schema' to update it manually.",
                )
                self.plan_issues.append({**issue, "severity": "warning"})
        except Unavailable:
            issue = problem(
                Path("schemas"),
                "Could not check which schemas Git tracks. Run 'planja schema' to update them manually.",
            )
            self.plan_issues.append({**issue, "severity": "warning"})
        except Invalid as exc:
            self.plan_issues.extend(exc.diagnostics)
        except OSError as exc:
            self.plan_issues.append(
                {
                    "file": Path(exc.filename or "schemas").name,
                    "field": "",
                    "line": None,
                    "severity": "warning",
                    "message": f"Could not update schemas. Check file permissions. {exc.strerror}",
                }
            )

    def refresh(self, files: set[str]) -> bool:
        with self.lock:
            # Timeout ticks retry only failed reads. Don't send another
            # update for the same error on every tick.
            files = files | self.retry_files
            self.retry_files = set()
            changed = False
            if files & PLAN_FILES:
                previous = self.plan_issues
                self._refresh_plan()
                changed = not self.retry_files or previous != self.plan_issues
            if "status.md" in files:
                try:
                    self.status = read_status(self.directory)
                    self.status_issues = []
                    changed = True
                except Invalid as exc:
                    if isinstance(exc, Unreadable):
                        self.retry_files.add("status.md")
                    else:
                        self.status = None
                    changed |= self.status_issues != exc.diagnostics
                    self.status_issues = exc.diagnostics
            if "layout.yaml" in files:
                try:
                    layout, revision = read_layout(self.path)
                except Invalid as exc:
                    if isinstance(exc, Unreadable):
                        self.retry_files.add("layout.yaml")
                    changed |= self.layout_issues != exc.diagnostics
                    self.layout_issues = exc.diagnostics
                    return changed
                # A save through this server already updated the cached revision.
                if self.layout_issues or revision != self.revision:
                    self.layout, self.revision = layout, revision
                    self.layout_issues = []
                    changed = True
            return changed

    def snapshot(self) -> dict:
        with self.lock:
            return {
                **self.plan,
                "project": self.key,
                "name": self.directory.name or "PlanJa",
                "layout": canonical(self.layout.positions, self.ids),
                "annotations": [item.model_dump() for item in self.layout.annotations],
                "revision": self.revision,
                "layoutValid": not self.layout_issues,
                "statusMarkdown": self.status,
                "diagnostics": self.plan_issues
                + self.layout_issues
                + self.status_issues,
            }

    def save(self, change: LayoutChange) -> str:
        with self.lock:
            if self.layout_issues or self.plan["config"] is None:
                raise Conflict("Fix the file errors before saving positions.")
            self.layout, self.revision = save_layout(self.path, change, self.ids)
            return self.revision


def create_app(
    directory: Path,
    port: int = PORT,
    *,
    token: str,
    closing: Callable[[], bool] = lambda: False,
) -> FastAPI:
    if not token:
        raise ValueError("A session token is required.")
    authorization = f"Bearer {token}".encode("ascii")
    project = Project(directory)
    history = project.history
    updated = asyncio.Event()
    suffix = "" if port == 80 else f":{port}"
    hosts = {HOST + suffix, "localhost" + suffix}

    def notify() -> None:
        nonlocal updated
        updated.set()
        updated = asyncio.Event()

    watch_failed = False

    async def watch() -> None:
        nonlocal watch_failed
        while True:
            try:
                async for changes in awatch(
                    project.directory,
                    recursive=False,
                    watch_filter=lambda _, path: Path(path).name in WATCHED,
                    debounce=300,
                    step=90,
                    rust_timeout=500,
                    yield_on_timeout=True,
                ):
                    if not changes and not watch_failed and not project.retry_files:
                        continue
                    # After a restart, catch up even if no more edits arrive.
                    files = (
                        WATCHED if watch_failed else {Path(p).name for _, p in changes}
                    )
                    changed = await asyncio.to_thread(project.refresh, files)
                    if changed or watch_failed:
                        watch_failed = False
                        notify()
            except Exception:
                if not watch_failed:
                    logger.exception("Could not watch the project. Retrying.")
                    watch_failed = True
                    notify()
                await asyncio.sleep(1)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        async with asyncio.TaskGroup() as tasks:
            watcher = tasks.create_task(watch())
            await asyncio.to_thread(project.refresh, WATCHED)
            try:
                yield
            finally:
                watcher.cancel()

    app = FastAPI(lifespan=lifespan, openapi_url=None)

    @app.middleware("http")
    async def local_only(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        host = request.headers.get("host")
        origin = request.headers.get("origin")
        if host not in hosts or (
            (origin is not None or request.method == "PUT")
            and origin != f"http://{host}"
        ):
            return Response(status_code=403)
        # The public app shell has no project data. Protect all API requests,
        # including the update stream, before reading any request body.
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
            request.headers.get("authorization", "").encode("latin-1"), authorization
        ):
            response = Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; img-src 'self' data: blob:; connect-src 'self' data: blob:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def bad_change(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"detail": "Check the layout revision, card positions and annotations."},
            status_code=422,
        )

    @app.get("/api/snapshot")
    async def snapshot() -> JSONResponse:
        data = await asyncio.to_thread(project.snapshot)
        if watch_failed:
            data["diagnostics"].append(
                problem(Path("Project"), "Live updates stopped. PlanJa will try again.")
            )
        return JSONResponse(data)

    @app.get("/api/history")
    def commits() -> list[dict[str, str]]:
        return history.commits()

    @app.get("/api/history/{sha}")
    def historical_snapshot(sha: str) -> JSONResponse:
        try:
            plan = history.snapshot(sha)
        except Unavailable as exc:
            raise HTTPException(404, str(exc)) from exc
        except Invalid as exc:
            issue = exc.diagnostics[0]
            detail = f"Cannot open this version. {issue['file']} {issue['message']}"
            raise HTTPException(422, detail) from exc
        plan.update(project=project.key, name=project.directory.name or "PlanJa")
        return JSONResponse(plan)

    @app.put("/api/layout")
    async def save(change: LayoutChange) -> dict[str, str]:
        try:
            revision = await asyncio.to_thread(project.save, change)
            notify()
            return {"revision": revision}
        except (Conflict, Invalid) as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(
                500,
                f"Could not save layout.yaml. Check file permissions. {exc.strerror}",
            ) from exc

    async def stream() -> AsyncGenerator[str]:
        event = updated
        yield ": listening\n\n"
        while not closing():
            try:
                await asyncio.wait_for(event.wait(), timeout=1)
            except TimeoutError:
                continue
            event = updated
            yield "data: update\n\n"

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        return StreamingResponse(stream(), media_type="text/event-stream")

    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True))

    return app
