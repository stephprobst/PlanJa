"""Read and replace the map layout. Never write the project itself."""

import hashlib
import re
import sys
from copy import deepcopy
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    TypeAdapter,
    ValidationError,
    field_validator,
)
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString

from .files import replace_file
from .model import Invalid, parse_document, read_optional
from .schemas import ID_PATTERN, Settings, Size

type Positions = dict[str, tuple[float, float]]


class Annotation(Settings):
    x: float
    y: float
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class Text(Annotation):
    type: Literal["text"]
    text: str
    font_size: float = Field(gt=0)

    @field_validator("text")
    @classmethod
    def normalize_line_breaks(cls, value: str) -> str:
        # Convert soft breaks from pasted text before removing other controls.
        value = re.sub(r"\r\n?|[\v\f\x85\u2028\u2029]", "\n", value)
        return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", value)


class Box(Annotation, Size):
    type: Literal["box"]
    line_width: float = Field(gt=0)


type Annotations = list[Annotated[Text | Box, Field(discriminator="type")]]
annotation_list = TypeAdapter(Annotations)


class Layout(BaseModel):
    positions: Positions = {}
    annotations: Annotations = []


class LayoutChange(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    revision: str
    positions: dict[str, tuple[StrictFloat, StrictFloat]]
    generated: dict[str, tuple[StrictFloat, StrictFloat]] = {}
    annotations: Annotations | None = None
    reset: StrictBool = False


class Conflict(Exception):
    """The layout or project changed before the browser saved."""


def _revision(path: Path, data: bytes | None) -> str:
    # A browser tab may outlive the server and reconnect to another project.
    content = b"" if data is None else b"file" + data
    return hashlib.sha256(bytes(path) + b"\0" + content).hexdigest()


def read_layout(path: Path) -> tuple[Layout, str]:
    data = read_optional(path)
    return parse_layout(path, data), _revision(path, data)


def parse_layout(path: Path, data: bytes | None) -> Layout:
    if data is None:
        return Layout()

    document = parse_document(path, data)
    raw = document.data
    if not isinstance(raw, dict):
        raise Invalid(
            [document.issue("List positions by ID, for example API: [0, 100].")]
        )
    try:
        notes = annotation_list.validate_python(
            raw.pop("_annotations", []), strict=True
        )
    except ValidationError as error:
        issue = error.errors()[0]
        loc = issue["loc"]
        # The union tag in the validation path is not a YAML key.
        field = loc[2:]
        message = {
            "color": "Use a color like #2563EB.",
            "text": "Enter plain text.",
            "x": "Use a finite number.",
            "y": "Use a finite number.",
            "width": "Use a positive width.",
            "height": "Use a positive height.",
            "line_width": "Use a positive line width.",
            "font_size": "Use a positive font size.",
        }.get(str(field[0]) if field else "", "Use a list of text and box annotations.")
        if issue["type"] == "extra_forbidden":
            message = "Remove this unknown annotation setting."
        raise Invalid(
            [document.issue(message, "_annotations", *loc[:1], *field)]
        ) from error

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
    return Layout(positions=positions, annotations=notes)


def canonical(positions: Positions, ids: dict[str, str]) -> Positions:
    return {ids.get(key.lower(), key): xy for key, xy in positions.items()}


def save_layout(
    path: Path, change: LayoutChange, ids: dict[str, str]
) -> tuple[Layout, str]:
    original = read_optional(path)
    existing = parse_layout(path, original)
    revision = _revision(path, original)
    if revision != change.revision:
        raise Conflict("The layout changed. Reload the map before editing it.")
    changes = canonical(change.positions, ids)
    if len(changes) != len(change.positions) or not changes.keys() <= set(ids.values()):
        raise ValueError("Send one position per card in the project.")
    if change.reset and set(changes) != set(ids.values()):
        raise Conflict("The list of cards changed. Reload before arranging the map.")

    result = {} if change.reset else canonical(existing.positions, ids)
    # Generated positions are suggestions from the start of a drag.
    # A card may have been renamed, removed or positioned since then.
    if not change.reset:
        for key, point in change.generated.items():
            if current := ids.get(key.lower()):
                result.setdefault(current, point)
    result.update(changes)
    notes = existing.annotations if change.annotations is None else change.annotations
    layout = Layout(positions=result, annotations=notes)
    data = _encode(layout, original, notes != existing.annotations)
    try:
        verified = parse_layout(path, data)
    except Invalid as error:
        raise ValueError(
            "Cannot read the new layout. The file is unchanged."
        ) from error
    if verified != layout:
        raise ValueError("Saving would change the layout data. The file is unchanged.")

    def check_revision() -> None:
        if _revision(path, read_optional(path)) != revision:
            raise Conflict("The layout changed. Reload before saving.")

    replace_file(path, data, check_revision)
    return layout, _revision(path, data)


def _encode(layout: Layout, original: bytes | None, notes_changed: bool) -> bytes:
    positions = layout.positions
    # Only use the round-trip loader after the safe parser validated the file.
    yaml = YAML(typ="rt")
    document = yaml.load(original) if original and b"#" in original else CommentedMap()
    keys = {key.lower(): key for key in positions}
    for key in list(document):
        if key == "_annotations":
            continue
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

    if not layout.annotations:
        document.pop("_annotations", None)
    elif notes_changed or "_annotations" not in document:
        items = []
        for note in layout.annotations:
            item = {"type": note.type, **note.model_dump()}
            for key, value in item.items():
                if isinstance(value, float) and value.is_integer():
                    item[key] = int(value)
            if isinstance(note, Text) and "\n" in note.text:
                item["text"] = LiteralScalarString(note.text)
            items.append(item)
        document["_annotations"] = items

    stream = StringIO()
    yaml.dump(document, stream)
    return stream.getvalue().encode()
