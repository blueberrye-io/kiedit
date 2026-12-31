"""Generate KiCad footprint (.kicad_mod) for a perfboard grid.

The perfboard is modeled as a large connector footprint — a grid of
through-hole pads at the board's pitch. Each pad is named R{row}C{col}
(1-indexed) for easy mapping from KiEdit grid coordinates.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from kiedit import __version__
from kiedit.core.model.board import Board


def _uid() -> str:
    return str(uuid4())


def _mm(value: float) -> str:
    return f"{value:.4f}"


def pad_name(row: int, col: int) -> str:
    """Generate pad name from 0-indexed grid coordinates. Pads are 1-indexed."""
    return f"R{row + 1}C{col + 1}"


def generate_perfboard_footprint(board: Board) -> str:
    """Generate a .kicad_mod S-expression for the perfboard."""
    fp_name = _footprint_name(board)

    lines = [
        f'(footprint "{fp_name}"',
        f'  (version 20240108)',
        f'  (generator "KiEdit")',
        f'  (generator_version "{__version__}")',
        f'  (layer "F.Cu")',
        f'  (descr "{board.name} - {board.rows}x{board.cols} perfboard grid at {board.pitch_mm}mm pitch")',
        f'  (attr exclude_from_pos_files exclude_from_bom)',
    ]

    # Reference and value text
    lines += [
        f'  (fp_text reference "REF**" (at 0 -2.5) (layer "F.SilkS")',
        f'    (effects (font (size 1 1) (thickness 0.15)))',
        f'    (uuid "{_uid()}")',
        f'  )',
        f'  (fp_text value "{fp_name}" (at 0 {_mm(board.height_mm + 2.5)}) (layer "F.Fab")',
        f'    (effects (font (size 1 1) (thickness 0.15)))',
        f'    (uuid "{_uid()}")',
        f'  )',
    ]

    # Board outline on Fab layer
    w = board.width_mm
    h = board.height_mm
    margin = board.pitch_mm / 2
    lines += [
        f'  (fp_rect (start {_mm(-margin)} {_mm(-margin)}) '
        f'(end {_mm(w + margin)} {_mm(h + margin)}) '
        f'(stroke (width 0.1) (type solid)) (layer "F.Fab") (fill none) '
        f'(uuid "{_uid()}"))',
    ]

    # Generate grid of pads
    for r in range(board.rows):
        for c in range(board.cols):
            x, y = board.pad_mm(r, c)
            name = pad_name(r, c)
            lines.append(
                f'  (pad "{name}" thru_hole circle '
                f'(at {_mm(x)} {_mm(y)}) '
                f'(size 1.6 1.6) (drill 1.0) '
                f'(layers "*.Cu" "*.Mask") '
                f'(uuid "{_uid()}"))'
            )

    lines.append(')')
    return "\n".join(lines)


def export_perfboard_footprint(board: Board, path: str | Path) -> None:
    """Write the perfboard footprint to a .kicad_mod file."""
    path = Path(path)
    content = generate_perfboard_footprint(board)
    with open(path, "w") as f:
        f.write(content)


def _footprint_name(board: Board) -> str:
    """Generate a footprint name for the board."""
    safe_name = board.name.replace(" ", "_").replace("/", "_")
    return f"KiEdit:{safe_name}_{board.rows}x{board.cols}_{board.pitch_mm}mm"
