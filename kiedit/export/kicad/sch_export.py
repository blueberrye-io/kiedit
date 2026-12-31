"""Export a KiEdit project to KiCad schematic format (.kicad_sch).

Generates a KiCad 9 schematic with:
- Each placed component as a symbol
- Net labels connecting component pins
- symbol_instances section for cross-referencing
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from kiedit import __version__
from kiedit.core.model.project import Project
from kiedit.core.model.component import Component


def _uid() -> str:
    return str(uuid4())


def _mm(value: float) -> str:
    return f"{value:.4f}"


class KiCadSchExporter:
    """Exports a Project to a .kicad_sch file."""

    def __init__(self, project: Project):
        self.project = project
        self.board = project.board
        self._instance_uuids: list[tuple[str, str, str, str]] = []
        # ref -> (x, y) on the sheet; filled by _component_instances, read by
        # _net_labels (so it must not be created lazily mid-generation).
        self._comp_positions: dict[str, tuple[float, float]] = {}
        # Physical netlist: a pin's label is the net it actually belongs to
        # (handles strip/via connectivity, not just "sits on a wire hole").
        self.netlist = project.netlist()

    def export(self, path: str | Path) -> None:
        path = Path(path)
        content = self._generate()
        with open(path, "w") as f:
            f.write(content)

    def _generate(self) -> str:
        self._sch_uuid = _uid()
        sections = [
            self._header(),
            self._lib_symbols(),
            self._component_instances(),
            self._net_labels(),
            self._symbol_instances(),
            ")",  # close kicad_sch
        ]
        return "\n".join(sections)

    def _header(self) -> str:
        return (
            '(kicad_sch\n'
            '  (version 20250114)\n'
            '  (generator "KiEdit")\n'
            f'  (generator_version "{__version__}")\n'
            '  (uuid "' + self._sch_uuid + '")\n'
            '  (paper "A3")\n'
        )

    def _lib_symbols(self) -> str:
        """Embed symbol definitions for all used components."""
        lines = ['  (lib_symbols']

        seen_defs = set()
        for comp in self.project.components:
            cdef = comp.comp_def
            if cdef.name in seen_defs:
                continue
            seen_defs.add(cdef.name)
            lines.append(_generate_component_symbol(cdef, _ref_prefix(comp.ref)))

        lines.append('  )')
        return "\n".join(lines)

    def _component_instances(self) -> str:
        """Place component symbols on the schematic."""
        lines = []

        x_base = 50.0
        y = 30.0

        for comp in self.project.components:
            n_pins = len(comp.comp_def.pins)
            # Space based on pin count
            symbol_height = max(n_pins + 1, 3) * 2.54
            lines.append(self._symbol_instance(comp, x_base, y + symbol_height / 2))
            y += symbol_height + 10.0

        return "\n".join(lines)

    def _symbol_instance(self, comp: Component, x: float, y: float) -> str:
        """Generate a symbol instance for a component."""
        cdef = comp.comp_def
        sym_lib = cdef.kicad_symbol
        inst_uuid = _uid()

        self._instance_uuids.append(
            (inst_uuid, comp.ref, comp.value or cdef.name, cdef.kicad_footprint)
        )

        # Store position for label generation
        self._comp_positions[comp.ref] = (x, y)

        lines = [
            f'  (symbol',
            f'    (lib_id "{sym_lib}")',
            f'    (at {_mm(x)} {_mm(y)} 0)',
            f'    (uuid "{inst_uuid}")',
            f'    (property "Reference" "{comp.ref}"',
            f'      (at {_mm(x)} {_mm(y - 3)} 0)',
            f'      (effects (font (size 1.27 1.27)))',
            f'    )',
            f'    (property "Value" "{comp.value or cdef.name}"',
            f'      (at {_mm(x)} {_mm(y + 3)} 0)',
            f'      (effects (font (size 1.27 1.27)))',
            f'    )',
            f'    (property "Footprint" "{cdef.kicad_footprint}"',
            f'      (at 0 0 0)',
            f'      (effects (font (size 1.27 1.27)) hide)',
            f'    )',
        ]

        for pin in cdef.pins:
            lines.append(f'    (pin "{pin.pin_number}" (uuid "{_uid()}"))')

        lines.append('  )')
        return "\n".join(lines)

    def _net_labels(self) -> str:
        """Generate net labels on component pins."""
        lines = []

        for comp in self.project.components:
            x_comp, y_comp = self._comp_positions[comp.ref]
            for j, (pin_name, abs_r, abs_c) in enumerate(comp.pin_positions()):
                net = self.netlist.net_of_pin(comp.ref, pin_name)
                if net is None or not net.declared:
                    continue
                label_y = y_comp + (j - len(comp.comp_def.pins) / 2) * 2.54
                lines.append(
                    f'  (label "{net.name}"\n'
                    f'    (at {_mm(x_comp)} {_mm(label_y)} 0)\n'
                    f'    (effects (font (size 1.27 1.27)))\n'
                    f'    (uuid "{_uid()}")\n'
                    f'  )'
                )

        return "\n".join(lines)

    def _symbol_instances(self) -> str:
        """Generate symbol_instances section for KiCad 7+ cross-referencing."""
        lines = ['  (symbol_instances']
        for inst_uuid, ref, value, footprint in self._instance_uuids:
            lines.append(
                f'    (path "/{inst_uuid}"\n'
                f'      (reference "{ref}")\n'
                f'      (unit 1)\n'
                f'      (value "{value}")\n'
                f'      (footprint "{footprint}")\n'
                f'    )'
            )
        lines.append('  )')
        return "\n".join(lines)


def export_schematic(project: Project, path: str | Path) -> None:
    """Export a project to .kicad_sch format."""
    KiCadSchExporter(project).export(path)


def _ref_prefix(ref: str) -> str:
    """Extract prefix from a reference designator (e.g., 'R1' -> 'R')."""
    return "".join(c for c in ref if c.isalpha())


def _generate_component_symbol(cdef, ref_prefix: str) -> str:
    """Generate a proper lib_symbols entry for a component definition.

    DIP-style ICs get two-column pin layouts (left/right).
    Passives and connectors get single-column layouts.
    """
    sym_lib = cdef.kicad_symbol
    sym_name = sym_lib.split(":")[1] if ":" in sym_lib else sym_lib
    pin_pitch = 2.54

    # Classify pins by column offset to detect DIP layout
    col_offsets = {pin.col_offset for pin in cdef.pins}
    is_dip = len(col_offsets) == 2 and len(cdef.pins) > 2

    if is_dip:
        # DIP layout: left column and right column
        min_col = min(col_offsets)
        max_col = max(col_offsets)
        left_pins = sorted(
            [p for p in cdef.pins if p.col_offset == min_col],
            key=lambda p: p.row_offset,
        )
        right_pins = sorted(
            [p for p in cdef.pins if p.col_offset == max_col],
            key=lambda p: p.row_offset,
        )
        n_rows = max(len(left_pins), len(right_pins))
        body_h = (n_rows + 1) * pin_pitch
        body_w = 10.0
        pin_len = 2.54

        body_top = body_h / 2
        body_bot = -body_h / 2
        body_left = -body_w / 2
        body_right = body_w / 2

        pin_lines = []
        # Left pins: point right (angle 0)
        for i, pin in enumerate(left_pins):
            py = body_top - (i + 1) * pin_pitch
            pin_lines.append(
                f'        (pin passive line '
                f'(at {_mm(body_left - pin_len)} {_mm(py)} 0) '
                f'(length {_mm(pin_len)}) '
                f'(name "{pin.name}" (effects (font (size 1.0 1.0)))) '
                f'(number "{pin.pin_number}" (effects (font (size 1.0 1.0)))))'
            )
        # Right pins: point left (angle 180)
        for i, pin in enumerate(right_pins):
            py = body_top - (i + 1) * pin_pitch
            pin_lines.append(
                f'        (pin passive line '
                f'(at {_mm(body_right + pin_len)} {_mm(py)} 180) '
                f'(length {_mm(pin_len)}) '
                f'(name "{pin.name}" (effects (font (size 1.0 1.0)))) '
                f'(number "{pin.pin_number}" (effects (font (size 1.0 1.0)))))'
            )
    else:
        # Simple layout: all pins in a column on the left
        n_pins = len(cdef.pins)
        body_h = max((n_pins + 1) * pin_pitch, 5.0)
        body_w = 5.0
        pin_len = 2.54

        body_top = body_h / 2
        body_bot = -body_h / 2
        body_left = -body_w / 2
        body_right = body_w / 2

        pin_lines = []
        y_start = (n_pins - 1) * pin_pitch / 2
        for i, pin in enumerate(cdef.pins):
            py = y_start - i * pin_pitch
            pin_lines.append(
                f'        (pin passive line '
                f'(at {_mm(body_left - pin_len)} {_mm(py)} 0) '
                f'(length {_mm(pin_len)}) '
                f'(name "{pin.name}" (effects (font (size 1.0 1.0)))) '
                f'(number "{pin.pin_number}" (effects (font (size 1.0 1.0)))))'
            )

    lines = [
        f'    (symbol "{sym_lib}"',
        f'      (pin_names (offset 1.016))',
        f'      (in_bom yes)',
        f'      (on_board yes)',
        f'      (property "Reference" "{ref_prefix}"',
        f'        (at 0 {_mm(body_top + 2)} 0)',
        f'        (effects (font (size 1.27 1.27)))',
        f'      )',
        f'      (property "Value" "{sym_name}"',
        f'        (at 0 {_mm(body_bot - 2)} 0)',
        f'        (effects (font (size 1.27 1.27)))',
        f'      )',
        f'      (property "Footprint" "{cdef.kicad_footprint}"',
        f'        (at 0 0 0)',
        f'        (effects (font (size 1.27 1.27)) hide)',
        f'      )',
        f'      (symbol "{sym_name}_0_1"',
        f'        (rectangle (start {_mm(body_left)} {_mm(body_top)}) '
        f'(end {_mm(body_right)} {_mm(body_bot)}) '
        f'(stroke (width 0.254) (type solid)) '
        f'(fill (type background)))',
        f'      )',
        f'      (symbol "{sym_name}_1_1"',
    ]
    lines.extend(pin_lines)
    lines.append(f'      )')
    lines.append(f'    )')
    return "\n".join(lines)
