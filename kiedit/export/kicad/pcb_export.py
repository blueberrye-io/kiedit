"""Export a KiEdit project to KiCad PCB format (.kicad_pcb).

Generates KiCad 9 S-expression format.
Only real components, nets, and board outline — no perfboard hole grid.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from kiedit import __version__
from kiedit.core.model.component import Component
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project


def _uid() -> str:
    return str(uuid4())


def _mm(value: float) -> str:
    """Format a float as mm string for KiCad."""
    return f"{value:.4f}"


class KiCadPcbExporter:
    """Exports a Project to a .kicad_pcb file."""

    def __init__(self, project: Project):
        self.project = project
        self.board = project.board
        # Assign a KiCad net id + label to each *physical* net (from the
        # geometric netlist) that actually connects something.  This is the
        # real connectivity — two pads joined by a wire share one id even if
        # the holes were touched by separate wire segments — and lone pins
        # carry no net (KiCad net 0).
        self.netlist = project.netlist()
        self._net_info: dict[int, tuple[int, str]] = {}   # id(Net) -> (id, label)
        nid = 0
        used: set[str] = set()
        for net in self.netlist.nets:
            if not net.is_connected:
                continue
            nid += 1
            label = net.name if net.declared else f"Net-{nid}"
            if label in used:                 # keep KiCad net names unique
                label = f"{label}-{nid}"
            used.add(label)
            self._net_info[id(net)] = (nid, label)

    def _net_at(self, row: int, col: int,
                layer: str | None = None) -> tuple[int, str] | None:
        """KiCad ``(net_id, label)`` for the hole at (row, col), or None.

        A hole can carry one net per layer (a jumper flying over a trace), so
        anything with a layer of its own must pass it — otherwise a trace can
        be labelled with the net that merely crosses above it.
        """
        net = self.netlist.net_at(row, col, layer)
        return self._net_info.get(id(net)) if net is not None else None

    def export(self, path: str | Path) -> None:
        path = Path(path)
        content = self._generate()
        with open(path, "w") as f:
            f.write(content)

    def _generate(self) -> str:
        sections = [
            self._header(),
            self._general(),
            self._layers(),
            self._setup(),
            self._nets_section(),
            self._board_outline(),
            self._component_footprints(),
            self._traces(),
            ")",  # close kicad_pcb
        ]
        return "\n".join(sections)

    def _header(self) -> str:
        return (
            '(kicad_pcb\n'
            '  (version 20241229)\n'
            '  (generator "KiEdit")\n'
            f'  (generator_version "{__version__}")\n'
        )

    def _general(self) -> str:
        return (
            '  (general\n'
            '    (thickness 1.6)\n'
            '    (legacy_teardrops no)\n'
            '  )\n'
        )

    def _layers(self) -> str:
        return (
            '  (layers\n'
            '    (0 "F.Cu" signal)\n'
            '    (31 "B.Cu" signal)\n'
            '    (36 "B.SilkS" user "B.Silkscreen")\n'
            '    (37 "F.SilkS" user "F.Silkscreen")\n'
            '    (38 "F.Fab" user)\n'
            '    (44 "Edge.Cuts" user)\n'
            '  )\n'
        )

    def _setup(self) -> str:
        return (
            '  (setup\n'
            '    (pad_to_mask_clearance 0.05)\n'
            '    (allow_soldermask_bridges_in_footprints no)\n'
            '    (pcbplotparams\n'
            '      (layerselection 0x00010fc_ffffffff)\n'
            '      (outputformat 1)\n'
            '    )\n'
            '  )\n'
        )

    def _nets_section(self) -> str:
        lines = ['  (net 0 "")']
        for nid, label in sorted(self._net_info.values()):
            lines.append(f'  (net {nid} "{label}")')
        return "\n".join(lines) + "\n"

    def _board_outline(self) -> str:
        """Draw the board edge as a rectangle on Edge.Cuts."""
        margin = self.board.pitch_mm / 2
        x0 = -margin
        y0 = -margin
        x1 = self.board.width_mm + margin
        y1 = self.board.height_mm + margin

        lines = []
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            sx, sy = corners[i]
            ex, ey = corners[(i + 1) % 4]
            lines.append(
                f'  (gr_line\n'
                f'    (start {_mm(sx)} {_mm(sy)})\n'
                f'    (end {_mm(ex)} {_mm(ey)})\n'
                f'    (stroke (width 0.1) (type solid))\n'
                f'    (layer "Edge.Cuts")\n'
                f'    (uuid "{_uid()}")\n'
                f'  )'
            )
        return "\n".join(lines) + "\n"

    def _component_footprints(self) -> str:
        """Export placed components as KiCad footprints."""
        lines = []
        for comp in self.project.components:
            lines.append(self._component_footprint(comp))
        return "\n".join(lines) + "\n"

    def _component_footprint(self, comp: Component) -> str:
        """Generate a single component footprint S-expression."""
        ox, oy = self.board.pad_mm(comp.row, comp.col)
        angle = comp.rotation.value

        fp_lines = [
            f'  (footprint "{comp.comp_def.kicad_footprint}"',
            f'    (layer "F.Cu")',
            f'    (uuid "{_uid()}")',
            f'    (at {_mm(ox)} {_mm(oy)} {angle})',
            f'    (property "Reference" "{comp.ref}"',
            f'      (at 0 -2 {angle})',
            f'      (layer "F.SilkS")',
            f'      (uuid "{_uid()}")',
            f'      (effects (font (size 1 1) (thickness 0.15)))',
            f'    )',
            f'    (property "Value" "{comp.value}"',
            f'      (at 0 2 {angle})',
            f'      (layer "F.SilkS")',
            f'      (uuid "{_uid()}")',
            f'      (effects (font (size 1 1) (thickness 0.15)))',
            f'    )',
        ]

        # Add pads.  NOTE on rotation: KiCad itself rotates each pad's local
        # (at x y) by the footprint angle, so pad coordinates must stay
        # UNROTATED here — rotating them too would double-rotate.  Only the
        # net lookup needs the true board position, hence pin.rotated() for
        # abs_r/abs_c but raw offsets for pad_x/pad_y.
        for pin in comp.comp_def.pins:
            dr, dc = pin.rotated(comp.rotation)
            pad_x = pin.col_offset * self.board.pitch_mm
            pad_y = pin.row_offset * self.board.pitch_mm

            abs_r = comp.row + dr
            abs_c = comp.col + dc
            net_line = ''
            info = self._net_at(abs_r, abs_c)
            if info:
                nid, label = info
                net_line = f' (net {nid} "{label}")'

            fp_lines.append(
                f'    (pad "{pin.pin_number}" thru_hole circle '
                f'(at {_mm(pad_x)} {_mm(pad_y)}) '
                f'(size 1.6 1.6) (drill 1.0) '
                f'(layers "*.Cu" "*.Mask"){net_line} '
                f'(uuid "{_uid()}"))'
            )

        fp_lines.append('  )')
        return "\n".join(fp_lines)

    def _traces(self) -> str:
        """Export wires as PCB traces (segments)."""
        lines = []
        for wire in self.project.wires:
            info = (self._net_at(*wire.path[0], layer=wire.layer)
                    if wire.path else None)
            nid = info[0] if info else 0
            for i in range(len(wire.path) - 1):
                r1, c1 = wire.path[i]
                r2, c2 = wire.path[i + 1]
                x1, y1 = self.board.pad_mm(r1, c1)
                x2, y2 = self.board.pad_mm(r2, c2)
                lines.append(
                    f'  (segment\n'
                    f'    (start {_mm(x1)} {_mm(y1)})\n'
                    f'    (end {_mm(x2)} {_mm(y2)})\n'
                    f'    (width 0.5)\n'
                    f'    (layer "{wire.layer}")\n'
                    f'    (net {nid})\n'
                    f'    (uuid "{_uid()}")\n'
                    f'  )'
                )
        return "\n".join(lines) + "\n"


def export_pcb(project: Project, path: str | Path) -> None:
    """Export a project to .kicad_pcb format."""
    KiCadPcbExporter(project).export(path)
