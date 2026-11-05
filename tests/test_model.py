"""Tests for the core data model."""

import pytest

from kiedit.core.model.board import Board, Zone, ZoneType
from kiedit.core.model.component import Component, ComponentDef, Pin, Rotation
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards import make_generic, make_common, load_builtin_board
from kiedit.core.library.components import get_component


class TestBoard:
    def test_generic_board(self):
        board = Board.generic(10, 15, 2.54)
        assert board.rows == 10
        assert board.cols == 15
        assert board.pitch_mm == 2.54
        assert board.width_mm == pytest.approx(14 * 2.54)
        assert board.height_mm == pytest.approx(9 * 2.54)

    def test_in_bounds(self):
        board = Board.generic(10, 10)
        assert board.in_bounds(0, 0)
        assert board.in_bounds(9, 9)
        assert not board.in_bounds(10, 0)
        assert not board.in_bounds(-1, 0)

    def test_pad_mm(self):
        board = Board.generic(10, 10, pitch_mm=2.54)
        x, y = board.pad_mm(3, 5)
        assert x == pytest.approx(5 * 2.54)
        assert y == pytest.approx(3 * 2.54)

    def test_zones(self):
        zone = Zone(ZoneType.FIXED, row_start=2, col_start=3, rows=4, cols=5, name="test")
        board = Board(name="test", rows=20, cols=20, zones=[zone])
        assert not board.is_free(3, 4)  # Inside fixed zone
        assert board.is_free(0, 0)      # Outside any zone
        assert board.zone_at(3, 4) is zone

    def test_all_pads(self):
        board = Board.generic(3, 4)
        pads = board.all_pads()
        assert len(pads) == 12


class TestComponent:
    def test_pin_rotation(self):
        pin = Pin(name="1", row_offset=0, col_offset=2)
        assert pin.rotated(Rotation.R0) == (0, 2)
        assert pin.rotated(Rotation.R90) == (-2, 0)
        assert pin.rotated(Rotation.R180) == (0, -2)
        assert pin.rotated(Rotation.R270) == (2, 0)

    def test_component_pin_positions(self):
        comp_def = ComponentDef(
            name="Test",
            pins=[
                Pin(name="1", row_offset=0, col_offset=0),
                Pin(name="2", row_offset=0, col_offset=2),
            ],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=5, col=10)
        positions = comp.pin_positions()
        assert ("1", 5, 10) in positions
        assert ("2", 5, 12) in positions

    def test_component_occupies(self):
        comp_def = ComponentDef(
            name="Test",
            pins=[Pin(name="1", row_offset=0, col_offset=0)],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=5, col=10)
        assert comp.occupies(5, 10)
        assert not comp.occupies(5, 11)

    def test_rotated_placement(self):
        comp_def = ComponentDef(
            name="Test",
            pins=[
                Pin(name="1", row_offset=0, col_offset=0),
                Pin(name="2", row_offset=0, col_offset=4),
            ],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=10, col=10, rotation=Rotation.R90)
        positions = comp.pin_positions()
        assert ("1", 10, 10) in positions
        assert ("2", 6, 10) in positions  # rotated 90°


class TestProject:
    def test_add_component(self):
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        comp_def = ComponentDef(
            name="Test",
            pins=[Pin(name="1", row_offset=0, col_offset=0)],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=5, col=5)
        project.add_component(comp)
        assert len(project.components) == 1

    def test_reject_out_of_bounds(self):
        board = Board.generic(10, 10)
        project = Project(name="test", board=board)
        comp_def = ComponentDef(
            name="Test",
            pins=[Pin(name="1", row_offset=0, col_offset=0)],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=15, col=5)
        with pytest.raises(ValueError, match="outside board bounds"):
            project.add_component(comp)

    def test_reject_overlap(self):
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        comp_def = ComponentDef(
            name="Test",
            pins=[Pin(name="1", row_offset=0, col_offset=0)],
        )
        c1 = Component(ref="T1", comp_def=comp_def, row=5, col=5)
        c2 = Component(ref="T2", comp_def=comp_def, row=5, col=5)
        project.add_component(c1)
        with pytest.raises(ValueError, match="overlaps"):
            project.add_component(c2)

    def test_reject_overlap_under_ic_body(self):
        """A part may not hide between a DIP's two pin rows.

        Those holes carry no pin, so a pin-only check waves it through — but
        the chip's package sits on them.
        """
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        dip = ComponentDef(
            name="DIP-8",
            pins=[Pin(name=str(i), row_offset=r, col_offset=c)
                  for i, (r, c) in enumerate(
                      [(0, 0), (0, 1), (0, 2), (0, 3),
                       (2, 3), (2, 2), (2, 1), (2, 0)], start=1)],
        )
        small = ComponentDef(name="R", pins=[Pin(name="1", row_offset=0,
                                                 col_offset=0)])
        project.add_component(Component(ref="U1", comp_def=dip, row=5, col=5))
        # (6, 6) is the empty middle row under the package — no pin there.
        assert not project.components[0].occupies(6, 6)
        assert project.components[0].body_covers(6, 6)
        with pytest.raises(ValueError, match="overlaps"):
            project.add_component(
                Component(ref="R1", comp_def=small, row=6, col=6))

    def test_two_pin_part_is_a_line_not_a_rectangle(self):
        """A diagonally placed 2-pin part must not claim its bounding box.

        ``place()`` takes any two holes, so an LED can sit diagonally.  Its
        body is a line between the leads — treating it as a rectangle would
        reject perfectly good placements nowhere near it.
        """
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        two_pin = ComponentDef(
            name="LED",
            pins=[Pin(name="1", row_offset=0, col_offset=0),
                  Pin(name="2", row_offset=4, col_offset=6)],
        )
        led = Component(ref="D1", comp_def=two_pin, row=2, col=2)
        project.add_component(led)
        assert len(led.body_holes()) == 2

        small = ComponentDef(name="R", pins=[Pin(name="1", row_offset=0,
                                                 col_offset=0)])
        # Inside the bounding box, but nowhere near either leg.
        project.add_component(Component(ref="R9", comp_def=small,
                                        row=4, col=5))

    def test_reject_fixed_zone(self):
        zone = Zone(ZoneType.FIXED, row_start=0, col_start=0, rows=5, cols=5)
        board = Board(name="test", rows=20, cols=20, zones=[zone])
        project = Project(name="test", board=board)
        comp_def = ComponentDef(
            name="Test",
            pins=[Pin(name="1", row_offset=0, col_offset=0)],
        )
        comp = Component(ref="T1", comp_def=comp_def, row=2, col=2)
        with pytest.raises(ValueError, match="fixed zone"):
            project.add_component(comp)

    def test_add_wire(self):
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        wire = Wire(net="VCC", path=[(0, 0), (0, 5), (5, 5)])
        project.add_wire(wire)
        assert len(project.wires) == 1

    def test_next_ref(self):
        board = Board.generic(10, 10)
        project = Project(name="test", board=board)
        assert project.next_ref("R") == "R1"
        assert project.next_ref("R") == "R2"
        assert project.next_ref("U") == "U1"

    def test_netlist(self):
        board = Board.generic(20, 20)
        project = Project(name="test", board=board)
        project.add_wire(Wire(net="VCC", path=[(0, 0), (0, 5)]))
        project.add_wire(Wire(net="GND", path=[(1, 0), (1, 5)]))
        netlist = project.netlist()
        names = {net.name for net in netlist.nets}
        assert {"VCC", "GND"} <= names
        assert netlist.net_at(0, 0).name == "VCC"
        assert netlist.net_at(1, 5).name == "GND"
        assert netlist.net_at(9, 9) is None

    def test_component_at(self):
        board = Board.generic(10, 10)
        project = Project(name="test", board=board)
        comp_def = ComponentDef(
            name="R", pins=[
                Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
                Pin(name="2", row_offset=0, col_offset=4, pin_number="2"),
            ],
        )
        comp = Component(ref="R1", comp_def=comp_def, row=2, col=3)
        project.add_component(comp)
        assert project.component_at(2, 3) is comp     # pin 1
        assert project.component_at(2, 7) is comp     # pin 2
        assert project.component_at(0, 0) is None


class TestDipPins:
    def test_dip28_geometry(self):
        """Standard IC numbering: left column top-down 1..N/2,
        right column bottom-up N/2+1..N."""
        from kiedit.core.library.components.library import _dip_pins
        pins = _dip_pins(28, row_span=3)
        by_num = {p.pin_number: (p.row_offset, p.col_offset) for p in pins}
        assert by_num["1"] == (0, 0)        # top left
        assert by_num["14"] == (13, 0)      # bottom left
        assert by_num["15"] == (13, 3)      # bottom right (CCW continues)
        assert by_num["28"] == (0, 3)       # top right
        assert len(pins) == 28

    def test_pin_headers(self):
        from kiedit.core.library.components import (
            make_pin_header_1xN, make_pin_header_2xN,
        )
        h1 = make_pin_header_1xN(6)
        assert h1.pin_count == 6
        assert {(p.row_offset, p.col_offset) for p in h1.pins} == {
            (r, 0) for r in range(6)
        }
        h2 = make_pin_header_2xN(3)
        assert h2.pin_count == 6


class TestLibrary:
    def test_get_resistor(self):
        r = get_component("Resistor")
        assert r.pin_count == 2
        assert r.kicad_symbol == "Device:R"

    def test_get_atmega(self):
        u = get_component("ATMega328P-PU")
        assert u.pin_count == 28
        # Check named pins
        vcc = u.pin_by_name("VCC")
        assert vcc is not None
        assert vcc.pin_number == "7"

    def test_get_unknown(self):
        with pytest.raises(KeyError):
            get_component("NonExistent")

    def test_common_boards(self):
        board = make_common("eurocard")
        assert board.rows == 39
        assert board.cols == 64

    def test_builtin_board(self):
        board = load_builtin_board("atmega328p_dev")
        assert board.name == "KiEdit ATMega328P Dev Board"
        assert board.sku == "KE-BOARD-328P-01"
        assert len(board.zones) > 0


