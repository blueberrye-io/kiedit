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


class TestRealisticParts:
    def test_resistor_bands(self):
        from kiedit.ui.parts_draw import resistor_bands, BAND, GOLD
        assert resistor_bands("470") == [BAND[4], BAND[7], BAND[1], GOLD]
        assert resistor_bands("10k") == [BAND[1], BAND[0], BAND[3], GOLD]
        assert resistor_bands("4k7") == [BAND[4], BAND[7], BAND[2], GOLD]
        assert resistor_bands("1M") == [BAND[1], BAND[0], BAND[5], GOLD]
        assert resistor_bands("100 Ω") == [BAND[1], BAND[0], BAND[1], GOLD]
        assert resistor_bands("") is None
        assert resistor_bands("abc") is None

    def test_realistic_render_draws_parts(self):
        from kiedit.ui.notebook import Breadboard
        from kiedit.ui.svg_render import render_board_svg
        bb = Breadboard("half", rails=True)
        bb.place("R1", "b9", "b12", "470")
        bb.place("D1", "d12", "d15", "rot", polarized=True)
        bb.place_lib("Q1", "c17", "Transistor_NPN", "BC547", rotation="R180")
        bb.place("SW1", "c20", "c22", "Taster")
        plain = render_board_svg(bb.project)
        real = render_board_svg(bb.project, realistic=True)
        assert plain != real
        assert "#e8d3a9" in real            # resistor body
        assert "#e53935" in real            # red LED dome
        assert "#2f2f33" in real            # TO-92 body
        assert "R1 470" in real and "Q1 BC547" in real

    def test_unknown_part_falls_back(self):
        from kiedit.ui.notebook import Breadboard
        from kiedit.ui.svg_render import render_board_svg
        bb = Breadboard("half")
        bb.place("X1", "a3", "a6", "irgendwas")
        real = render_board_svg(bb.project, realistic=True)
        assert "X1" in real
