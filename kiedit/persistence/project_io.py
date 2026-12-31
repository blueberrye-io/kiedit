"""Save and load KiEdit projects in JSON format."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, ComponentDef, Pin, Rotation
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.components import get_component
from kiedit.core.library.boards.loader import load_board, _board_from_dict


def save_project(project: Project, path: str | Path) -> None:
    """Save a project to a .kiedit JSON file."""
    data = _project_to_dict(project)
    path = Path(path)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def load_project(path: str | Path) -> Project:
    """Load a project from a .kiedit JSON file."""
    path = Path(path)
    with open(path) as f:
        data = json.load(f)
    return _project_from_dict(data)


def _project_to_dict(project: Project) -> dict[str, Any]:
    return {
        "kiedit_version": "0.1.0",     # of the file format, not of the program
        "name": project.name,
        "board": _board_to_dict(project.board),
        "components": [_component_to_dict(c) for c in project.components],
        "wires": [_wire_to_dict(w) for w in project.wires],
    }


def _project_from_dict(data: dict) -> Project:
    board = _board_from_dict(data["board"])
    project = Project(name=data["name"], board=board)

    for cd in data.get("components", []):
        comp_def = _comp_def_from_dict(cd)
        comp = Component(
            ref=cd["ref"],
            comp_def=comp_def,
            row=cd["row"],
            col=cd["col"],
            rotation=Rotation(cd.get("rotation", 0)),
            value=cd.get("value", ""),
            # Preserve no-connect history; absent (old files) → default all-NC.
            no_connect=set(cd["no_connect"]) if "no_connect" in cd else None,
        )
        project.components.append(comp)  # Skip validation on load
        # Update ref counters
        prefix = "".join(c for c in cd["ref"] if c.isalpha())
        num = int("".join(c for c in cd["ref"] if c.isdigit()) or "0")
        project._ref_counters[prefix] = max(
            project._ref_counters.get(prefix, 0), num
        )

    for wd in data.get("wires", []):
        wire = Wire(
            net=wd["net"],
            path=[tuple(p) for p in wd["path"]],
            layer=wd.get("layer", "F.Cu"),
        )
        project.wires.append(wire)

    return project


def _board_to_dict(board: Board) -> dict[str, Any]:
    zones = []
    for z in board.zones:
        zd: dict[str, Any] = {
            "name": z.name,
            "zone_type": z.zone_type.value,
            "row_start": z.row_start,
            "col_start": z.col_start,
            "rows": z.rows,
            "cols": z.cols,
        }
        if z.fixed_components:
            zd["fixed_components"] = z.fixed_components
        if z.pre_routes:
            zd["pre_routes"] = [
                {"net": pr.net, "pads": [list(p) for p in pr.pads]}
                for pr in z.pre_routes
            ]
        zones.append(zd)

    result: dict[str, Any] = {
        "name": board.name,
        "rows": board.rows,
        "cols": board.cols,
        "pitch_mm": board.pitch_mm,
    }
    if board.gap_after_row is not None:
        result["gap_after_row"] = board.gap_after_row
        result["gap_mm"] = board.gap_mm
    if board.extra_gaps:
        result["extra_gaps"] = {str(k): v for k, v in board.extra_gaps.items()}
    if board.row_labels:
        result["row_labels"] = list(board.row_labels)
    if board.strip_groups:
        result["strip_groups"] = [list(g) for g in board.strip_groups]
    if board.bus_rows:
        result["bus_rows"] = list(board.bus_rows)
    if board.sku:
        result["sku"] = board.sku
    if board.description:
        result["description"] = board.description
    if zones:
        result["zones"] = zones
    return result


def _component_to_dict(comp: Component) -> dict[str, Any]:
    d: dict[str, Any] = {
        "ref": comp.ref,
        "component": comp.comp_def.name,
        "row": comp.row,
        "col": comp.col,
    }
    if comp.rotation != Rotation.R0:
        d["rotation"] = comp.rotation.value
    # Parts placed by span (place()) or across a breadboard channel
    # (place_ic()) have their own pin geometry — the library entry of the
    # same name would put the legs elsewhere on reload.  Store it.
    if not _matches_library(comp.comp_def):
        d["pins"] = [[p.name, p.pin_number, p.row_offset, p.col_offset]
                     for p in comp.comp_def.pins]
        if comp.comp_def.body:
            d["body"] = comp.comp_def.body
    if comp.value:
        d["value"] = comp.value
    # Stored explicitly (not just non-default) so the cleared/dangling state
    # survives a round-trip; sorted for stable diffs.
    d["no_connect"] = sorted(comp.no_connect)
    return d


def _wire_to_dict(wire: Wire) -> dict[str, Any]:
    d: dict[str, Any] = {
        "net": wire.net,
        "path": [list(p) for p in wire.path],
    }
    if wire.layer != "F.Cu":
        d["layer"] = wire.layer
    return d


def _pin_key(comp_def: ComponentDef) -> list[tuple]:
    return [(p.name, p.pin_number, p.row_offset, p.col_offset) for p in comp_def.pins]


def _matches_library(comp_def: ComponentDef) -> bool:
    """True if the library entry of this name has the same pin geometry."""
    try:
        lib = get_component(comp_def.name)
    except KeyError:
        return False
    return _pin_key(lib) == _pin_key(comp_def) and lib.body == comp_def.body


def _comp_def_from_dict(cd: dict) -> ComponentDef:
    """Library definition, or the stored geometry if the file carries one."""
    if "pins" not in cd:
        return get_component(cd["component"])
    try:
        lib = get_component(cd["component"])
    except KeyError:
        lib = None
    pins = [Pin(name=n, pin_number=str(num), row_offset=dr, col_offset=dc)
            for n, num, dr, dc in cd["pins"]]
    return ComponentDef(
        name=cd["component"], pins=pins,
        category=lib.category if lib else "",
        kicad_symbol=lib.kicad_symbol if lib else "",
        kicad_footprint=lib.kicad_footprint if lib else "",
        description=lib.description if lib else "",
        body=cd.get("body", ""),
    )
