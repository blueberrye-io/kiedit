"""Generate KiCad schematic symbol (.kicad_sym) for a perfboard grid.

The symbol shows the perfboard as a large rectangle with pins along
the edges (and internally for large boards). Each pin corresponds to
a pad in the footprint, named R{row}C{col}.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from kiedit import __version__
from kiedit.core.model.board import Board
from kiedit.export.kicad.footprint_gen import pad_name, _footprint_name, _mm


def _uid() -> str:
    return str(uuid4())


def _symbol_name(board: Board) -> str:
    safe_name = board.name.replace(" ", "_").replace("/", "_")
    return f"KiEdit:{safe_name}_{board.rows}x{board.cols}"


def generate_perfboard_symbol(board: Board) -> str:
    """Generate a .kicad_sym library containing the perfboard symbol.

    Pins are arranged around the symbol box. For a perfboard grid, we lay
    out pins in rows — each row of pads gets a horizontal row of pins in
    the symbol, making it easy to read.
    """
    lib_name = _symbol_name(board)
    sym_name = lib_name.split(":")[-1] if ":" in lib_name else lib_name

    # Pin spacing in schematic units (mils -> mm, KiCad uses mm in .kicad_sym)
    pin_pitch = 2.54  # Standard schematic grid

    # Layout: pins arranged in a grid matching the physical board
    # Left side: column labels, pins go right
    # Symbol body width/height to enclose all pins
    body_w = (board.cols + 1) * pin_pitch
    body_h = (board.rows + 1) * pin_pitch

    lines = [
        f'(kicad_symbol_lib',
        f'  (version 20231120)',
        f'  (generator "KiEdit")',
        f'  (generator_version "{__version__}")',
        f'  (symbol "{sym_name}"',
        f'    (in_bom no)',
        f'    (on_board yes)',
        f'    (property "Reference" "B"',
        f'      (at 0 {_mm(body_h / 2 + 3)} 0)',
        f'      (effects (font (size 1.27 1.27)))',
        f'    )',
        f'    (property "Value" "{sym_name}"',
        f'      (at 0 {_mm(-body_h / 2 - 3)} 0)',
        f'      (effects (font (size 1.27 1.27)))',
        f'    )',
        f'    (property "Footprint" "{_footprint_name(board)}"',
        f'      (at 0 0 0)',
        f'      (effects (font (size 1.27 1.27)) hide)',
        f'    )',
        f'    (symbol "{sym_name}_0_1"',
    ]

    # Draw body rectangle
    x0 = -pin_pitch
    y0 = -pin_pitch
    x1 = board.cols * pin_pitch
    y1 = board.rows * pin_pitch
    lines.append(
        f'      (rectangle (start {_mm(x0)} {_mm(y0)}) '
        f'(end {_mm(x1)} {_mm(y1)}) '
        f'(stroke (width 0.254) (type solid)) '
        f'(fill (type background)))'
    )

    lines.append(f'    )')  # close symbol_0_1

    # Pin unit — all pins in unit 1
    lines.append(f'    (symbol "{sym_name}_1_1"')

    # Place pins: one per grid position
    # Pins on the left edge point right, pins on the right edge point left
    # For simplicity, place all pins on the left side pointing right
    # grouped by row
    for r in range(board.rows):
        for c in range(board.cols):
            name = pad_name(r, c)
            pin_x = c * pin_pitch  # Pin connects at grid position
            pin_y = r * pin_pitch

            # Place pin at its grid position, length 0 (directly on the symbol)
            lines.append(
                f'      (pin passive line (at {_mm(pin_x)} {_mm(pin_y)} 0) '
                f'(length 0) '
                f'(name "{name}" (effects (font (size 0.5 0.5)) hide)) '
                f'(number "{name}" (effects (font (size 0.5 0.5)) hide)))'
            )

    lines.append(f'    )')  # close symbol_1_1
    lines.append(f'  )')    # close symbol
    lines.append(f')')      # close lib

    return "\n".join(lines)


def generate_used_pads_symbol(board: Board, used_pads: set[tuple[int, int]]) -> str:
    """Generate a compact symbol containing only electrically active pads.

    Pins are sorted by (row, col) and arranged vertically in the symbol.
    Pin names/numbers match footprint pad names (R{row+1}C{col+1}).
    """
    sym_name = _symbol_name(board).split(":")[-1]
    lib_name = _symbol_name(board)

    sorted_pads = sorted(used_pads)
    pin_pitch = 2.54
    n_pins = len(sorted_pads)

    # Symbol body dimensions
    body_w = 10.0  # fixed width
    body_h = max((n_pins + 1) * pin_pitch, 5.0)

    lines = [
        f'    (symbol "{lib_name}"',
        f'      (in_bom no)',
        f'      (on_board yes)',
        f'      (property "Reference" "B"',
        f'        (at 0 {_mm(body_h / 2 + 2)} 0)',
        f'        (effects (font (size 1.27 1.27)))',
        f'      )',
        f'      (property "Value" "{sym_name}"',
        f'        (at 0 {_mm(-body_h / 2 - 2)} 0)',
        f'        (effects (font (size 1.27 1.27)))',
        f'      )',
        f'      (property "Footprint" "{_footprint_name(board)}"',
        f'        (at 0 0 0)',
        f'        (effects (font (size 1.27 1.27)) hide)',
        f'      )',
        f'      (symbol "{sym_name}_0_1"',
        f'        (rectangle (start {_mm(-body_w / 2)} {_mm(body_h / 2)}) '
        f'(end {_mm(body_w / 2)} {_mm(-body_h / 2)}) '
        f'(stroke (width 0.254) (type solid)) '
        f'(fill (type background)))',
        f'      )',
        f'      (symbol "{sym_name}_1_1"',
    ]

    # Place pins vertically, centered on the body
    y_start = (n_pins - 1) * pin_pitch / 2
    for i, (r, c) in enumerate(sorted_pads):
        name = pad_name(r, c)
        pin_y = y_start - i * pin_pitch
        lines.append(
            f'        (pin passive line '
            f'(at {_mm(-body_w / 2 - pin_pitch)} {_mm(pin_y)} 0) '
            f'(length {_mm(pin_pitch)}) '
            f'(name "{name}" (effects (font (size 1.0 1.0)))) '
            f'(number "{name}" (effects (font (size 1.0 1.0)))))'
        )

    lines.append(f'      )')  # close symbol_1_1
    lines.append(f'    )')    # close symbol

    return "\n".join(lines)


def generate_used_pads_symbol_lib(board: Board, used_pads: set[tuple[int, int]]) -> str:
    """Generate a standalone .kicad_sym library with the used-pads symbol."""
    sym_content = generate_used_pads_symbol(board, used_pads)
    # De-indent for standalone lib (inline version is indented for embedding)
    sym_content = "\n".join(line[4:] if line.startswith("    ") else line
                           for line in sym_content.split("\n"))
    lines = [
        f'(kicad_symbol_lib',
        f'  (version 20231120)',
        f'  (generator "KiEdit")',
        f'  (generator_version "{__version__}")',
        sym_content,
        f')',
    ]
    return "\n".join(lines)


def export_perfboard_symbol(board: Board, path: str | Path,
                            used_pads: set[tuple[int, int]] | None = None) -> None:
    """Write the perfboard symbol library to a .kicad_sym file."""
    path = Path(path)
    if used_pads is not None:
        content = generate_used_pads_symbol_lib(board, used_pads)
    else:
        content = generate_perfboard_symbol(board)
    with open(path, "w") as f:
        f.write(content)
