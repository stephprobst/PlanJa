"""Read a plan without modifying its source files."""

import json
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from ruamel.yaml import YAML, YAMLError
from ruamel.yaml.nodes import MappingNode, Node, SequenceNode

from .files import replace_file, retry_locked
from .schemas import BUILTINS, ID_PATTERN, MARKER, Config, project_schema

PACKAGE = Path(__file__).parent
EXAMPLES = PACKAGE / "examples"
if not EXAMPLES.is_dir():
    EXAMPLES = PACKAGE.parents[1] / "examples"
type Diagnostic = dict[str, Any]


class Invalid(Exception):
    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = diagnostics
        super().__init__(
            "\n".join(f"{d['file']} {d['field']} {d['message']}" for d in diagnostics)
        )


def problem(
    path: Path, message: str, line: int | None = None, field: str = ""
) -> Diagnostic:
    return {
        "file": path.name,
        "line": line,
        "field": field,
        "message": message,
        "severity": "error",
    }


@dataclass
class Document:
    path: Path
    root: Node | None
    data: Any

    def issue(self, message: str, *loc: Any) -> Diagnostic:
        """Walk only the requested path. A missing key points to its parent."""
        node = self.root
        line = 1
        for key in loc:
            if isinstance(node, MappingNode):
                for key_node, value_node in node.value:
                    if key_node.value == key:
                        node = value_node
                        line = key_node.start_mark.line + 1
                        break
                else:
                    break
            elif isinstance(node, SequenceNode) and isinstance(key, int):
                node = node.value[key]
                line = node.start_mark.line + 1
            else:
                break
        return problem(self.path, message, line, ".".join(map(str, loc)))


def parse_document(path: Path, data: str | bytes) -> Document:
    yaml = YAML(typ="safe", pure=True)
    yaml.version = (1, 2)
    try:
        text = data.decode("utf-8") if isinstance(data, bytes) else data
        root = yaml.compose(text)
        if yaml.version != (1, 2):
            raise Invalid([problem(path, "Use YAML 1.2.", 1)])
        value = yaml.constructor.construct_document(root) if root else None
        return Document(path, root, value)
    # Invalid tags and version directives can raise built-in exceptions in ruamel.
    except (
        YAMLError,
        ValueError,
        RecursionError,
        OverflowError,
        TypeError,
        LookupError,
        AssertionError,
    ) as error:
        mark = getattr(error, "problem_mark", None)
        reason = getattr(error, "problem", None) or str(error)
        message = (
            f"Check the YAML. {reason.splitlines()[0]}" if reason else "Check the YAML."
        )
        if isinstance(error, UnicodeDecodeError):
            message = "Save the file as UTF-8."
        raise Invalid(
            [problem(path, message, mark.line + 1 if mark else None)]
        ) from error


class Unreadable(Invalid):
    """The file may become readable without another edit."""


def read_optional(path: Path) -> bytes | None:
    def read() -> bytes | None:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(mode):
            raise Invalid([problem(path, f"Provide a regular file named {path.name}.")])
        return path.read_bytes()

    try:
        return retry_locked(read)
    except OSError as error:
        raise Unreadable(
            [problem(path, f"Check read access. {error.strerror}")]
        ) from error


def _read(path: Path) -> bytes:
    data = read_optional(path)
    if data is None:
        raise Unreadable([problem(path, f"Provide a regular file named {path.name}.")])
    return data


def read_yaml(path: Path) -> Any:
    return parse_document(path, _read(path)).data


def _settings(doc: Document) -> Config:
    try:
        config = Config.model_validate(doc.data)
    except ValidationError as error:
        errors = []
        for item in error.errors():
            loc = item["loc"]
            message = {
                "missing": "Add this setting.",
                "extra_forbidden": "Remove this unknown setting.",
                "string_pattern_mismatch": "Use a color like #2563EB."
                if loc and loc[-1] in ("color", "background_color")
                else "Enter a nonblank name.",
            }.get(item["type"], item["msg"].removeprefix("Value error, "))
            errors.append(doc.issue(message, *loc))
        raise Invalid(errors) from error
    if config.default_status not in config.statuses:
        raise Invalid(
            [doc.issue("Choose a status listed in statuses.", "default_status")]
        )
    return config


def _ids(doc: Document) -> dict[str, str]:
    if not isinstance(doc.data, dict):
        raise Invalid(
            [doc.issue("List deliverables by ID. Use {} for an empty project.")]
        )
    result = {}
    for key in doc.data:
        if not isinstance(key, str) or not re.fullmatch(ID_PATTERN, key):
            raise Invalid(
                [
                    doc.issue(
                        'Start the ID with a letter. Use letters, digits, _ or -. Quote YAML keywords such as "true".',
                        key,
                    )
                ]
            )
        if key.lower() in result:
            raise Invalid(
                [doc.issue(f"Rename this ID. It matches {result[key.lower()]}.", key)]
            )
        result[key.lower()] = key
    return result


def _validate_card(doc: Document, key: str, config: Config) -> list[Diagnostic]:
    data = doc.data[key]
    if not isinstance(data, dict):
        return [doc.issue("Add a mapping with a title and description.", key)]
    issues = []
    for field in data:
        if field not in BUILTINS and field not in config.fields:
            issues.append(
                doc.issue("Remove this field or define it in config.yaml.", key, field)
            )
    for field in ("title", "description"):
        value = data.get(field)
        if not isinstance(value, str) or (field == "title" and not value.strip()):
            issues.append(doc.issue(f"Enter text for {field}.", key, field))
    status = data.get("status", config.default_status)
    if not isinstance(status, str) or status not in config.statuses:
        issues.append(doc.issue("Choose a status from config.yaml.", key, "status"))
    for field in ("badges", "depends_on"):
        values = data.get(field, [])
        if not isinstance(values, list):
            issues.append(doc.issue("Enter a list of IDs.", key, field))
            continue
        for index, value in enumerate(values):
            if field == "badges":
                if not isinstance(value, str) or value not in config.badges:
                    issues.append(
                        doc.issue("Choose a badge from config.yaml.", key, field, index)
                    )
            elif not isinstance(value, str) or not re.fullmatch(ID_PATTERN, value):
                issues.append(
                    doc.issue("Enter a valid deliverable ID.", key, field, index)
                )
    for name, spec in config.fields.items():
        if name not in data:
            if spec.required:
                issues.append(doc.issue(f"Add the required field '{name}'.", key, name))
        elif not spec.accepts(data[name]):
            kind = {
                "url": "an HTTP or HTTPS URL",
                "number": "a number",
                "boolean": "true or false",
                "string": "text",
            }[spec.type]
            issues.append(doc.issue(f"Enter {kind}.", key, name))
        elif spec.options and data[name] not in spec.options:
            issues.append(doc.issue(f"Choose one of {spec.options}.", key, name))
    return issues


def _build(config: Config, doc: Document) -> dict[str, Any]:
    ids = _ids(doc)
    errors = [issue for key in doc.data for issue in _validate_card(doc, key, config)]
    if errors:
        raise Invalid(errors)

    cards, edges, warnings = [], [], []
    for key, data in doc.data.items():
        deps: list[str] = []
        for index, ref in enumerate(data.get("depends_on", [])):
            if ref.lower() not in ids:
                ids[ref.lower()] = ref
                warning = doc.issue(
                    f"Define {ref} or correct the reference.", key, "depends_on", index
                )
                warnings.append({**warning, "severity": "warning"})
            source = ids[ref.lower()]
            if source not in deps:
                edges.append({"source": source, "target": key})
                deps.append(source)
        cards.append(
            {
                "id": key,
                "title": data["title"],
                "description": data["description"],
                "status": data.get("status", config.default_status),
                "badges": data.get("badges", []),
                "depends_on": deps,
                "fields": {name: data[name] for name in config.fields if name in data},
                "placeholder": False,
            }
        )
    for key in ids.values():
        if key not in doc.data:
            cards.append(
                {
                    "id": key,
                    "title": "Missing deliverable",
                    "description": f"Define {key} in project.yaml.",
                    "status": config.default_status,
                    "badges": [],
                    "depends_on": [],
                    "fields": {},
                    "placeholder": True,
                }
            )
    return {
        "config": config.model_dump(exclude_none=True),
        "cards": cards,
        "edges": edges,
        "diagnostics": warnings,
    }


def parse_plan(config: bytes, project: bytes) -> dict[str, Any]:
    return _build(
        _settings(parse_document(Path("config.yaml"), config)),
        parse_document(Path("project.yaml"), project),
    )


def load_plan(directory: Path) -> dict[str, Any]:
    return parse_plan(
        _read(directory / "config.yaml"), _read(directory / "project.yaml")
    )


def parse_status(data: bytes | None) -> str | None:
    try:
        return data.decode("utf-8-sig") if data is not None else None
    except UnicodeDecodeError as error:
        raise Invalid(
            [problem(Path("status.md"), "Save the file as UTF-8.")]
        ) from error


def read_status(directory: Path) -> str | None:
    return parse_status(read_optional(directory / "status.md"))


def _schema_folder(directory: Path) -> Path:
    folder = directory / ".planja"
    if (
        folder.is_symlink()
        or folder.is_junction()
        or (folder.exists() and not folder.is_dir())
    ):
        raise Invalid([problem(folder, "Use a regular folder for .planja.")])
    return folder


def _schemas(plan: dict[str, Any]) -> dict[str, bytes]:
    ids = [card["id"] for card in plan["cards"] if not card["placeholder"]]
    schema = project_schema(plan["config"], ids)
    return {
        ".planja/config.schema.json": (PACKAGE / "config.schema.json").read_bytes(),
        ".planja/project.schema.json": (
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
        ).encode(),
    }


def _ignore_schemas(path: Path) -> None:
    original = read_optional(path)
    data = original or b""
    rules = data.removeprefix(b"\xef\xbb\xbf").splitlines()
    if b"/.planja/" in rules or b".planja/" in rules:
        return
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    if data and not data.endswith(b"\n"):
        data += newline

    def check() -> None:
        if read_optional(path) != original:
            raise Invalid([problem(path, "The file changed. Try again.")])

    replace_file(path, data + b"/.planja/" + newline, check)


def initialize(directory: Path, empty: bool = False) -> None:
    config = (EXAMPLES / "config.yaml").read_bytes()
    project = (EXAMPLES / "project.yaml").read_bytes()
    if empty:
        project = project.splitlines()[0] + b"\n{}\n"
    plan = parse_plan(config, project)
    folder = _schema_folder(directory)
    files = {"config.yaml": config, "project.yaml": project, **_schemas(plan)}
    conflicts = [
        problem(path, "This file already exists. Choose another directory.")
        for name in files
        if (path := directory / name).exists() or path.is_symlink()
    ]
    if conflicts:
        raise Invalid(conflicts)
    directory.mkdir(parents=True, exist_ok=True)
    _ignore_schemas(directory / ".gitignore")
    folder.mkdir(exist_ok=True)
    for name, contents in files.items():
        with (directory / name).open("xb") as target:
            target.write(contents)


def refresh_schemas(
    directory: Path,
    plan: dict[str, Any],
    *,
    tracked: Callable[[list[str]], set[str]] | None = None,
) -> set[str]:
    """Return the names of stale schemas left alone during automatic refresh."""
    folder = _schema_folder(directory)
    updates = {}
    for name, contents in _schemas(plan).items():
        path = directory / name
        if path.exists() or path.is_symlink():
            existing = _read(path)
            if existing == contents:
                continue
            try:
                schema = json.loads(existing)
            except (ValueError, RecursionError):
                schema = None
            if not isinstance(schema, dict) or schema.get("$comment") != MARKER:
                raise Invalid(
                    [
                        problem(
                            path,
                            "Move this file before refreshing. PlanJa cannot verify who created it.",
                        )
                    ]
                )
        updates[name] = contents
    skipped = tracked(list(updates)) if tracked and updates else set()
    if updates.keys() - skipped:
        folder.mkdir(exist_ok=True)
    for name, contents in updates.items():
        if name not in skipped:
            replace_file(directory / name, contents)
    return skipped
