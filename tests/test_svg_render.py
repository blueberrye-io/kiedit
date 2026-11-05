"""Direct tests for the SVG renderer (kiedit/ui/svg_render.py)."""

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component
from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire
from kiedit.core.library.components import get_component
from kiedit.ui.svg_render import NC_DANGLING, NC_OPEN, render_board_svg


def _proj(rows=6, cols=8):
    return Project(name="t", board=Board.generic(rows, cols))


class TestRenderBoardSvg:
    def test_empty_project_renders(self):
        svg = render_board_svg(_proj())
        assert svg.startswith("<svg") and svg.endswith("</svg>")
        assert svg.count("<circle") == 6 * 8          # one pad per hole

    def test_unknown_colour_passes_through_raw(self):
        proj = _proj()
        proj.add_wire(Wire(net="N", path=[(0, 0), (0, 3)]))
        svg = render_board_svg(proj, wire_colors=["#123456"])
        assert 'stroke="#123456"' in svg

    def test_show_nc_toggles_pin_rings(self):
        proj = _proj()
        comp = Component(ref="R1", comp_def=get_component("Resistor"),
                         row=1, col=1)
        proj.add_component(comp)
        with_nc = render_board_svg(proj, show_nc=True)
        without = render_board_svg(proj, show_nc=False)
        assert NC_OPEN in with_nc                      # untouched pins = grey
        assert NC_OPEN not in without

    def test_dangling_pin_marker_is_red(self):
        proj = _proj()
        comp = Component(ref="R1", comp_def=get_component("Resistor"),
                         row=1, col=1)
        proj.add_component(comp)
        w = Wire(net="N", path=[(1, 1), (0, 1)])
        proj.add_wire(w)                               # clears NC on pin 1
        proj.remove_wire(w)                            # now dangling
        svg = render_board_svg(proj)
        assert NC_DANGLING in svg

    def test_two_layer_wires_get_bridge_casing(self):
        proj = _proj()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 4)], layer="B.Cu"))
        proj.add_wire(Wire(net="B", path=[(1, 2), (3, 2)], layer="F.Cu"))
        svg = render_board_svg(proj)
        assert 'stroke-width="6"' in svg               # jumper casing present
