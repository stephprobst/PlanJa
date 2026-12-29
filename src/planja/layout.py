"""Read and replace the map layout. Never write the project itself."""

import hashlib
import re
import stat
import sys
import time
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat
from ruamel.yaml import YAML

from .model import Invalid, parse_document, problem
from .schemas import ID_PATTERN

type Positions = dict[str, tuple[float, float]]


class LayoutChange(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    revision: str
    positions: dict[str, tuple[StrictFloat, StrictFloat]]
    reset: StrictBool = False


class Conflict(Exception):
    """The layout or project changed before the browser saved."""


def _retry_locked[T](operation: Callable[[], T]) -> T:
    # Windows file locks can briefly prevent both reads and replacement.
    for delay in (0.05, 0.1, 0.2):
        try:
            return operation()
        except PermissionError:
            time.sleep(delay)
    return operation()


def _read_bytes(path: Path) -> bytes | None:
    def read() -> bytes:
        if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
            raise Invalid([problem(path, "Use a regular file for the layout.")])
        return path.read_bytes()

    try:
        return _retry_locked(read)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise Invalid(
            [problem(path, f"Check access to the layout. {exc.strerror}")]
        ) from exc


def _revision(path: Path, data: bytes | None) -> str:
    # A browser tab may outlive the server and reconnect to another project.
    content = b"" if data is None else b"file" + data
    return hashlib.sha256(bytes(path) + b"\0" + content).hexdigest()


def read_layout(path: Path) -> tuple[Positions, str]:
    data = _read_bytes(path)
    return parse_layout(path, data), _revision(path, data)


def parse_layout(path: Path, data: bytes | None) -> Positions:
    if data is None:
        return {}

    document = parse_document(path, data)
    raw = document.data
    if not isinstance(raw, dict):
        raise Invalid(
            [document.issue("List positions by ID, for example API: [0, 100].")]
        )
    positions: Positions = {}
    seen = set()
    for key, value in raw.items():
        if not isinstance(key, str) or not re.fullmatch(ID_PATTERN, key):
            raise Invalid(
                [document.issue("Use a deliverable ID for each position.", key)]
            )
        if key.lower() in seen:
            raise Invalid([document.issue("Keep only one position for this ID.", key)])
        seen.add(key.lower())
        if not (
            isinstance(value, list)
            and len(value) == 2
            and all(
                isinstance(n, int | float)
                and not isinstance(n, bool)
                and abs(n) <= sys.float_info.max
                for n in value
            )
        ):
            raise Invalid(
                [document.issue("Use two finite numbers, for example [0, 100].", key)]
            )
        positions[key] = (value[0], value[1])
    return positions


def canonical(positions: Positions, ids: dict[str, str]) -> Positions:
    return {ids.get(key.lower(), key): xy for key, xy in positions.items()}


def save_layout(
    path: Path, change: LayoutChange, ids: dict[str, str]
) -> tuple[Positions, str]:
    existing, revision = read_layout(path)
    if revision != change.revision:
        raise Conflict("The layout changed. Reload the map before moving cards.")
    changes = canonical(change.positions, ids)
    if len(changes) != len(change.positions) or not changes.keys() <= set(ids.values()):
        raise ValueError("Send one position per card in the project.")
    if change.reset and set(changes) != set(ids.values()):
        raise Conflict("The list of cards changed. Reload before arranging the map.")

    result = {} if change.reset else canonical(existing, ids)
    result.update(changes)
    data = _encode(result)
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
        temp.write(data)
        temp.close()

        def replace() -> None:
            # Check for external edits again after each wait.
            if _revision(path, _read_bytes(path)) != revision:
                raise Conflict("The layout changed. Reload before saving.")
            Path(temp.name).replace(path)

        _retry_locked(replace)
    return result, _revision(path, data)


def _encode(positions: Positions) -> bytes:
    yaml = YAML(typ="safe", pure=True)
    yaml.sort_base_mapping_type_on_output = False
    stream = StringIO()
    yaml.dump(
        {
            key: [int(n) if n.is_integer() else n for n in xy]
            for key, xy in positions.items()
        },
        stream,
    )
    return stream.getvalue().encode()
