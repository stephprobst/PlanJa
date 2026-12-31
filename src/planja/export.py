"""Create a read-only map without starting a server or changing the project."""

import json
from pathlib import Path

from .files import replace_file
from .layout import read_layout
from .model import Invalid, load_plan, problem, read_status

VIEWER = Path(__file__).with_name("static") / "standalone.html"
CARD_KEYS = ("id", "title", "description", "status", "badges", "placeholder")
FIELD_KEYS = ("type", "label", "unit", "show_in")


def _snapshot(directory: Path, plan: dict) -> dict:
    layout, _ = read_layout(directory / "layout.yaml")
    status = read_status(directory)
    # Match the browser's export. Omit hidden values and unused field options
    # from the file itself, even though the viewer would not display them.
    config = plan["config"]
    fields = {
        key: {k: field[k] for k in FIELD_KEYS if k in field}
        for key, field in config["fields"].items()
        if field["show_in"] != "hidden"
    }
    cards = []
    for card in plan["cards"]:
        visible = {k: card[k] for k in CARD_KEYS}
        visible["fields"] = {k: v for k, v in card["fields"].items() if k in fields}
        cards.append(visible)
    ids = {card["id"].lower(): card["id"] for card in plan["cards"]}
    return {
        "plan": {
            "name": directory.resolve().name or "PlanJa",
            "config": {
                "card": config["card"],
                "statuses": config["statuses"],
                "badges": config["badges"],
                "fields": fields,
            },
            "cards": cards,
            "edges": plan["edges"],
            "layout": {
                ids[key.lower()]: xy
                for key, xy in layout.positions.items()
                if key.lower() in ids
            },
            "annotations": [item.model_dump() for item in layout.annotations],
            "statusMarkdown": status,
            "project": "",
            "revision": "",
            "layoutValid": True,
            "diagnostics": [],
        },
        "settings": {
            "theme": "system",
            "filters": {},
            "hide": False,
            "locked": True,
            "mini": False,
            "statusOpen": bool(status and status.strip()),
        },
    }


def export_html(directory: Path, output: Path) -> list[dict]:
    # Validate and replace the link target so we keep its permissions.
    output = output.resolve()
    if output.suffix.lower() not in {".html", ".htm"}:
        raise Invalid(
            [problem(output, "Choose an output file ending in .html or .htm.")]
        )
    plan = load_plan(directory)
    snapshot = _snapshot(directory, plan)
    try:
        template = VIEWER.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise Invalid(
            [problem(VIEWER, "Reinstall PlanJa or build the frontend.")]
        ) from exc
    # A closing script tag ends even a non-executable JSON block.
    data = json.dumps(snapshot, separators=(",", ":")).replace("<", r"\u003c")
    html = template.replace("<!--PLANJA_DATA-->", data, 1)
    replace_file(output, html.encode("utf-8"))
    return plan["diagnostics"]
