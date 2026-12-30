"""Read saved plans directly from the local Git object database."""

import os
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

from .layout import canonical, parse_layout
from .model import Invalid, parse_plan, parse_status

PLAN_FILES = {"config.yaml", "project.yaml"}
WATCHED = PLAN_FILES | {"layout.yaml", "status.md"}

# Windows consults the parent process when deciding whether to search
# the current folder for executables. Set this before looking up Git.
if os.name == "nt":
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


class Unavailable(Exception):
    """The selected Git version cannot be displayed."""


class History:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._known: set[str] = set()

    def _git(self, *args: str, data: bytes = b"") -> bytes:
        # Keep partial clones offline too. Never fetch missing objects.
        try:
            if os.name == "nt":
                cwd = Path.cwd()
                folders = os.environ.get("PATH", "").split(os.pathsep)
                search = os.pathsep.join(
                    folder
                    for folder in folders
                    if os.path.isabs(folder) and Path(folder) != cwd
                )
                git = shutil.which("git.exe", path=search)
            else:
                git = shutil.which("git")
            if not git:
                raise Unavailable("Git is not installed or is missing from PATH.")
            return subprocess.run(
                [git, "--no-pager", "-C", str(self.directory), *args],
                input=data,
                capture_output=True,
                check=True,
                timeout=10,
                env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
            ).stdout
        except (OSError, subprocess.SubprocessError) as error:
            raise Unavailable("Git could not read this version locally.") from error

    def tracked_files(self, names: list[str]) -> set[str]:
        """Check the index, including staged files and local deletions."""
        # A worktree can have a .git file instead of a directory.
        markers = (p / ".git" for p in (self.directory, *self.directory.parents))
        if not any(p.is_file() or (p / "HEAD").is_file() for p in markers):
            return set()
        files = self._git("-c", "core.fsmonitor=false", "ls-files", "-z", "--", *names)
        tracked = files.split(b"\0")
        return {name for name in names if name.encode() in tracked}

    def commits(self) -> list[dict[str, str]]:
        try:
            log = self._git(
                "log",
                "--first-parent",
                "--root",
                "--no-color",
                "--no-decorate",
                "--no-show-signature",
                "--no-notes",
                "--encoding=UTF-8",
                "-z",
                "--format=%H%x09%cI%x09%s",
                "HEAD",
                "--",
                *WATCHED,
            )
        except Unavailable:
            # Git is optional. A new repository may not have a commit yet.
            self._known = set()
            return []

        commits = []
        for record in log.decode("utf-8", errors="replace").split("\0"):
            fields = record.split("\t", 2)
            if len(fields) == 3 and re.fullmatch(
                r"[a-f0-9]{40}(?:[a-f0-9]{24})?", fields[0]
            ):
                sha, date, subject = fields
                commits.append({"hash": sha, "date": date, "subject": subject})
        self._known = {commit["hash"] for commit in commits}
        return commits

    def _files(self, sha: str) -> dict[str, bytes]:
        # Only pass a full ID from the project's own history to Git.
        if sha not in self._known:
            self.commits()
            if sha not in self._known:
                raise Unavailable("This version is not in the project history.")

        tree = self._git("ls-tree", "-z", sha, "--", *WATCHED)
        blobs = {}
        for entry in tree.split(b"\0"):
            if entry:
                info, name = entry.split(b"\t", 1)
                mode, _, oid = info.split()
                if mode in {b"100644", b"100755"}:
                    blobs[name.decode()] = oid
        for name in sorted(PLAN_FILES):
            if name not in blobs:
                raise Unavailable(f"This version has no regular file named {name}.")

        # Read all four blobs with one process, without checkout or content filters.
        requests = b"".join(oid + b"\n" for oid in blobs.values())
        stream = BytesIO(self._git("cat-file", "--batch", data=requests))
        files = {}
        for name in blobs:
            header = stream.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise Unavailable(f"Git could not read {name} in this version.")
            files[name] = stream.read(int(header[2]))
            stream.read(1)  # newline
        return files

    def snapshot(self, sha: str) -> dict:
        files = self._files(sha)
        plan = parse_plan(files["config.yaml"], files["project.yaml"])
        ids = {card["id"].lower(): card["id"] for card in plan["cards"]}
        plan.update(
            revision="",
            layout={},
            annotations=[],
            layoutValid=True,
            statusMarkdown=None,
        )
        try:
            layout = parse_layout(Path("layout.yaml"), files.get("layout.yaml"))
            plan["layout"] = canonical(layout.positions, ids)
            plan["annotations"] = [item.model_dump() for item in layout.annotations]
        except Invalid as error:
            plan["layoutValid"] = False
            plan["diagnostics"].extend(error.diagnostics)
        try:
            plan["statusMarkdown"] = parse_status(files.get("status.md"))
        except Invalid as error:
            plan["diagnostics"].extend(error.diagnostics)
        return plan
