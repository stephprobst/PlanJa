"""Read and replace the map layout. Never write the project itself."""

import hashlib
import re
import sys
from copy import deepcopy
from io import StringIO
from pathlib import Path

from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .files import replace_file
from .model import Invalid, parse_document, read_optional
from .schemas import ID_PATTERN

type Positions = dict[str, tuple[float, float]]


class LayoutChange(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    revision: str
    positions: dict[str, tuple[StrictFloat, StrictFloat]]
    generated: dict[str, tuple[StrictFloat, StrictFloat]] = {}
    reset: StrictBool = False


class Conflict(Exception):
    """The layout or project changed before the browser saved."""


def _revision(path: Path, data: bytes | None) -> str:
    # A browser tab may outlive the server and reconnect to another project.
    content = b"" if data is None else b"file" + data
    return hashlib.sha256(bytes(path) + b"\0" + content).hexdigest()


def read_layout(path: Path) -> tuple[Positions, str]:
    data = read_optional(path)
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
    original = read_optional(path)
    existing = parse_layout(path, original)
    revision = _revision(path, original)
    if revision != change.revision:
        raise Conflict("The layout changed. Reload the map before moving cards.")
    changes = canonical(change.positions, ids)
    if len(changes) != len(change.positions) or not changes.keys() <= set(ids.values()):
        raise ValueError("Send one position per card in the project.")
    if change.reset and set(changes) != set(ids.values()):
        raise Conflict("The list of cards changed. Reload before arranging the map.")

    result = {} if change.reset else canonical(existing, ids)
    # Generated positions are suggestions from the start of a drag.
    # A card may have been renamed, removed or positioned since then.
    if not change.reset:
        for key, point in change.generated.items():
            if current := ids.get(key.lower()):
                result.setdefault(current, point)
    result.update(changes)
    data = _encode(result, original)

    def check_revision() -> None:
        if _revision(path, read_optional(path)) != revision:
            raise Conflict("The layout changed. Reload before saving.")

    replace_file(path, data, check_revision)
    return result, _revision(path, data)


def _encode(positions: Positions, original: bytes | None) -> bytes:
    # Only use the round-trip loader after the safe parser validated the file.
    yaml = YAML(typ="rt")
    document = yaml.load(original) if original and b"#" in original else CommentedMap()
    keys = {key.lower(): key for key in positions}
    for key in list(document):
        current = keys.get(key.lower())
        if current is None:
            del document[key]
        elif current != key:
            document[current] = document.pop(key)
            if key in document.ca.items:
                document.ca.items[current] = document.ca.items.pop(key)

    for key, xy in positions.items():
        values = [int(n) if n.is_integer() else n for n in xy]
        if key in document:
            # Keep coordinate comments without moving any YAML aliases.
            pair = deepcopy(document[key])
            pair[0], pair[1] = values
        else:
            pair = CommentedSeq(values)
            pair.fa.set_flow_style()
        document[key] = pair

    stream = StringIO()
    yaml.dump(document, stream)
    return stream.getvalue().encode()
