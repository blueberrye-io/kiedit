"""Import component definitions from KiCad's installed libraries.

Parses .kicad_mod (footprint) and .kicad_sym (symbol) files to extract
pin/pad data and build KiEdit ComponentDef objects.

KiCad libraries are CC-BY-SA 4.0 — we read from the user's local install,
no bundling or redistribution.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

from kiedit.core.model.component import ComponentDef, Pin


# ── S-expression parser ──────────────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    """Tokenize KiCad S-expression text into a flat list of tokens."""
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in ' \t\n\r':
            i += 1
        elif c == '(':
            tokens.append('(')
            i += 1
        elif c == ')':
            tokens.append(')')
            i += 1
        elif c == '"':
            # Quoted string
            j = i + 1
            while j < n and text[j] != '"':
                if text[j] == '\\':
                    j += 1
                j += 1
            tokens.append(text[i + 1:j])
            i = j + 1
        else:
            # Unquoted atom
            j = i
            while j < n and text[j] not in ' \t\n\r()':
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


def _parse_sexpr(tokens: list[str], pos: int = 0) -> tuple:
    """Parse tokens into nested tuples. Returns (result, next_pos)."""
    if pos >= len(tokens):
        raise ValueError("Malformed S-expression: unexpected end of input")
    if tokens[pos] == '(':
        items = []
        pos += 1
        while True:
            if pos >= len(tokens):
                raise ValueError(
                    "Malformed S-expression: unclosed '(' at end of input"
                )
            if tokens[pos] == ')':
                break
            item, pos = _parse_sexpr(tokens, pos)
            items.append(item)
        return tuple(items), pos + 1
    else:
        return tokens[pos], pos + 1


def parse_sexpr(text: str):
    """Parse KiCad S-expression text into nested tuples."""
    tokens = _tokenize(text)
    result, _ = _parse_sexpr(tokens, 0)
    return result


def _find_nodes(tree, name: str) -> list[tuple]:
    """Find all child nodes with a given name in a parsed S-expression."""
    results = []
    if isinstance(tree, tuple) and len(tree) > 0:
        if tree[0] == name:
            results.append(tree)
        for child in tree[1:]:
            results.extend(_find_nodes(child, name))
    return results


def _find_node(tree, name: str):
    """Find first child node with a given name."""
    nodes = _find_nodes(tree, name)
    return nodes[0] if nodes else None


def _get_child(tree, name: str):
    """Get the first direct child node with a given name."""
    if isinstance(tree, tuple):
        for child in tree[1:]:
            if isinstance(child, tuple) and len(child) > 0 and child[0] == name:
                return child
    return None


# ── KiCad library paths ──────────────────────────────────────────────


_KICAD_PATHS = [
    # macOS
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport",
    # Linux
    "/usr/share/kicad",
    "/usr/local/share/kicad",
    # Windows (common)
    r"C:\Program Files\KiCad\share\kicad",
    r"C:\Program Files\KiCad\8.0\share\kicad",
    r"C:\Program Files\KiCad\7.0\share\kicad",
]


def find_kicad_path() -> Path | None:
    """Find KiCad's shared data directory."""
    # Check KICAD environment variables first
    for env_var in ("KICAD8_FOOTPRINT_DIR", "KICAD7_FOOTPRINT_DIR",
                    "KICAD_DATA", "KICAD"):
        val = os.environ.get(env_var)
        if val and Path(val).exists():
            # Navigate up if this points to a subdirectory
            p = Path(val)
            if (p / "footprints").exists():
                return p
            if (p.parent / "footprints").exists():
                return p.parent
    for p in _KICAD_PATHS:
        if Path(p).exists():
            return Path(p)
    return None


# ── Footprint parser ─────────────────────────────────────────────────


@dataclass
class KiCadPad:
    """A pad from a KiCad footprint."""
    number: str
    x_mm: float
    y_mm: float
    shape: str  # circle, rect, roundrect, oval
    size_x: float
    size_y: float
    drill: float
    thru_hole: bool


def parse_footprint(path: Path) -> tuple[str, list[KiCadPad], dict]:
    """Parse a .kicad_mod file. Returns (name, pads, properties)."""
    text = path.read_text()
    tree = parse_sexpr(text)

    name = tree[1] if len(tree) > 1 else path.stem
    if isinstance(name, tuple):
        name = str(name)

    # Extract description
    descr_node = _get_child(tree, "descr")
    descr = descr_node[1] if descr_node and len(descr_node) > 1 else ""

    # Extract pads
    pads = []
    for node in tree[1:]:
        if isinstance(node, tuple) and node[0] == "pad":
            pad = _parse_pad_node(node)
            if pad:
                pads.append(pad)

    props = {"description": descr, "name": name}
    return name, pads, props


def _parse_pad_node(node: tuple) -> KiCadPad | None:
    """Parse a single pad S-expression node."""
    if len(node) < 4:
        return None

    number = node[1]
    pad_type = node[2]  # thru_hole, smd, etc.
    shape = node[3]     # circle, rect, roundrect, oval

    thru_hole = pad_type == "thru_hole"

    x, y = 0.0, 0.0
    size_x, size_y = 1.6, 1.6
    drill = 0.8

    for child in node[4:]:
        if isinstance(child, tuple) and len(child) > 0:
            if child[0] == "at" and len(child) >= 3:
                x = float(child[1])
                y = float(child[2])
            elif child[0] == "size" and len(child) >= 3:
                size_x = float(child[1])
                size_y = float(child[2])
            elif child[0] == "drill" and len(child) >= 2:
                drill = float(child[1])

    return KiCadPad(
        number=number, x_mm=x, y_mm=y,
        shape=shape, size_x=size_x, size_y=size_y,
        drill=drill, thru_hole=thru_hole,
    )


# ── Symbol parser ────────────────────────────────────────────────────


@dataclass
class KiCadPin:
    """A pin from a KiCad symbol."""
    name: str
    number: str
    pin_type: str  # passive, power_in, bidirectional, etc.
    x_mm: float
    y_mm: float


def parse_symbol_lib(path: Path, symbol_name: str) -> list[KiCadPin] | None:
    """Parse a .kicad_sym file and extract pins for a specific symbol.

    Handles `extends` inheritance — if the symbol extends another,
    follows the chain to find the actual pin definitions.
    """
    text = path.read_text()
    tree = parse_sexpr(text)

    # Build a map of symbol names to their nodes
    symbols = {}
    for child in tree[1:]:
        if isinstance(child, tuple) and child[0] == "symbol":
            sym_name = child[1]
            symbols[sym_name] = child

    # Resolve extends chain
    target = symbol_name
    visited = set()
    while target in symbols:
        if target in visited:
            break
        visited.add(target)
        node = symbols[target]
        extends = _get_child(node, "extends")
        if extends:
            target = extends[1]
        else:
            break

    if target not in symbols:
        return None

    # Find the _1_1 sub-symbol (contains pin definitions)
    base_node = symbols[target]
    pins = []
    for child in base_node[1:]:
        if isinstance(child, tuple) and child[0] == "symbol":
            sub_name = child[1]
            if sub_name.endswith("_1_1"):
                pins.extend(_extract_pins(child))

    return pins if pins else None


def _extract_pins(symbol_node: tuple) -> list[KiCadPin]:
    """Extract pins from a symbol sub-node."""
    pins = []
    for child in symbol_node[1:]:
        if isinstance(child, tuple) and child[0] == "pin":
            pin = _parse_pin_node(child)
            if pin:
                pins.append(pin)
    return pins


def _parse_pin_node(node: tuple) -> KiCadPin | None:
    """Parse a single pin S-expression node."""
    if len(node) < 3:
        return None

    pin_type = node[1]  # passive, power_in, bidirectional, etc.

    x, y = 0.0, 0.0
    name = ""
    number = ""

    for child in node[2:]:
        if isinstance(child, tuple) and len(child) > 0:
            if child[0] == "at" and len(child) >= 3:
                x = float(child[1])
                y = float(child[2])
            elif child[0] == "name" and len(child) >= 2:
                name = child[1]
            elif child[0] == "number" and len(child) >= 2:
                number = child[1]

    return KiCadPin(name=name, number=number, pin_type=pin_type,
                    x_mm=x, y_mm=y)


# ── Component builder ────────────────────────────────────────────────


def pads_to_grid(pads: list[KiCadPad], pitch_mm: float = 2.54
                 ) -> list[Pin] | None:
    """Convert KiCad pad positions (mm) to grid-unit offsets.

    Returns None if pads don't align to the grid (e.g., SMD parts).
    Only processes thru_hole pads.
    """
    thru_pads = [p for p in pads if p.thru_hole]
    if not thru_pads:
        return None

    # Use pad "1" as origin, or first pad if no "1"
    origin = next((p for p in thru_pads if p.number == "1"), thru_pads[0])
    ox, oy = origin.x_mm, origin.y_mm

    pins = []
    for pad in thru_pads:
        dx = pad.x_mm - ox
        dy = pad.y_mm - oy

        # Convert mm to grid units, check alignment
        col_f = dx / pitch_mm
        row_f = dy / pitch_mm

        col = round(col_f)
        row = round(row_f)

        # Allow small tolerance for rounding (0.1mm)
        if abs(col_f - col) > 0.04 or abs(row_f - row) > 0.04:
            # Pad doesn't sit on grid — skip or warn
            continue

        pins.append(Pin(
            name=pad.number,
            row_offset=row,
            col_offset=col,
            pin_number=pad.number,
        ))

    return pins if pins else None


def apply_symbol_names(pins: list[Pin], sym_pins: list[KiCadPin]) -> None:
    """Update pin names from symbol pin data (matching by pin number)."""
    name_map = {sp.number: sp.name for sp in sym_pins}
    for pin in pins:
        if pin.pin_number in name_map:
            pin.name = name_map[pin.pin_number]


def import_component(
    footprint_lib: str,
    footprint_name: str,
    symbol_lib: str | None = None,
    symbol_name: str | None = None,
    name: str | None = None,
    category: str = "imported",
    pitch_mm: float = 2.54,
    kicad_path: Path | None = None,
) -> ComponentDef | None:
    """Import a component from KiCad's installed libraries.

    Args:
        footprint_lib: Footprint library name (e.g., "Package_DIP")
        footprint_name: Footprint name (e.g., "DIP-28_W7.62mm")
        symbol_lib: Symbol library name (e.g., "MCU_Microchip_ATmega")
        symbol_name: Symbol name (e.g., "ATmega328P-P")
        name: Component name for KiEdit (defaults to footprint_name)
        category: Component category
        pitch_mm: Grid pitch for offset calculation
        kicad_path: Override KiCad data path

    Returns:
        ComponentDef or None if import fails.
    """
    if kicad_path is None:
        kicad_path = find_kicad_path()
    if kicad_path is None:
        return None

    # Parse footprint
    fp_dir = kicad_path / "footprints" / f"{footprint_lib}.pretty"
    fp_file = fp_dir / f"{footprint_name}.kicad_mod"
    if not fp_file.exists():
        return None

    fp_name, pads, props = parse_footprint(fp_file)
    pins = pads_to_grid(pads, pitch_mm)
    if pins is None:
        return None

    # Optionally enrich with symbol pin names
    if symbol_lib and symbol_name:
        sym_file = kicad_path / "symbols" / f"{symbol_lib}.kicad_sym"
        if sym_file.exists():
            sym_pins = parse_symbol_lib(sym_file, symbol_name)
            if sym_pins:
                apply_symbol_names(pins, sym_pins)

    comp_name = name or footprint_name
    kicad_sym = f"{symbol_lib}:{symbol_name}" if symbol_lib and symbol_name else ""
    kicad_fp = f"{footprint_lib}:{footprint_name}"

    return ComponentDef(
        name=comp_name,
        category=category,
        pins=pins,
        kicad_symbol=kicad_sym,
        kicad_footprint=kicad_fp,
        description=props.get("description", ""),
    )


# ── Batch import helpers ─────────────────────────────────────────────


def list_footprints(library: str, kicad_path: Path | None = None,
                    thru_hole_only: bool = True) -> list[str]:
    """List available footprints in a KiCad footprint library."""
    if kicad_path is None:
        kicad_path = find_kicad_path()
    if kicad_path is None:
        return []

    fp_dir = kicad_path / "footprints" / f"{library}.pretty"
    if not fp_dir.exists():
        return []

    names = []
    for f in sorted(fp_dir.glob("*.kicad_mod")):
        if thru_hole_only:
            head = f.read_text()[:2000]
            if "through_hole" not in head and "thru_hole" not in head:
                continue
        names.append(f.stem)
    return names


def list_footprint_libraries(kicad_path: Path | None = None) -> list[str]:
    """List available KiCad footprint libraries."""
    if kicad_path is None:
        kicad_path = find_kicad_path()
    if kicad_path is None:
        return []

    fp_dir = kicad_path / "footprints"
    return sorted(d.stem for d in fp_dir.iterdir()
                  if d.suffix == ".pretty" and d.is_dir())
