"""Load board definitions from JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from kiedit.core.model.board import Board, Zone, ZoneType, PreRoute


BOARDS_DIR = Path(__file__).parent


def load_board(path: str | Path) -> Board:
    """Load a board definition from a JSON file."""
    path = Path(path)
    with open(path) as f:
        data = json.load(f)
    return _board_from_dict(data)


def list_builtin_boards() -> list[str]:
    """List names of all built-in board definition files."""
    return [p.stem for p in BOARDS_DIR.glob("*.json")]


def load_builtin_board(name: str) -> Board:
    """Load a built-in board definition by name (without .json extension)."""
    path = BOARDS_DIR / f"{name}.json"
    if not path.exists():
        available = ", ".join(list_builtin_boards())
        raise FileNotFoundError(
            f"No built-in board '{name}'. Available: {available}"
        )
    return load_board(path)


def _board_from_dict(data: dict) -> Board:
    """Parse a board definition dict into a Board object."""
    zones = []
    for zd in data.get("zones", []):
        pre_routes = [
            PreRoute(net=pr["net"], pads=[tuple(p) for p in pr["pads"]])
            for pr in zd.get("pre_routes", [])
        ]
        zone = Zone(
            zone_type=ZoneType(zd["zone_type"]),
            row_start=zd["row_start"],
            col_start=zd["col_start"],
            rows=zd["rows"],
            cols=zd["cols"],
            name=zd.get("name", ""),
            fixed_components=zd.get("fixed_components", []),
            pre_routes=pre_routes,
        )
        zones.append(zone)

    return Board(
        name=data["name"],
        rows=data["rows"],
        cols=data["cols"],
        pitch_mm=data.get("pitch_mm", 2.54),
        zones=zones,
        sku=data.get("sku"),
        description=data.get("description", ""),
        # Breadboard substrate (absent in perfboard files → perfboard)
        gap_after_row=data.get("gap_after_row"),
        gap_mm=data.get("gap_mm", 0.0),
        extra_gaps={int(k): v for k, v in data.get("extra_gaps", {}).items()},
        row_labels=data.get("row_labels"),
        strip_groups=[tuple(g) for g in data.get("strip_groups", [])],
        bus_rows=tuple(data.get("bus_rows", ())),
    )
