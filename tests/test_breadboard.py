"""Tests for breadboard support — board model gap, breadboard factory, jig geometry."""

import pytest

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, ComponentDef, Pin
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards import make_breadboard, row_label, label_to_row
from kiedit.core.library.boards.breadboard import BREADBOARD_SIZES, DIP_GAP_MM


# ── Board gap support ────────────────────────────────────────────────


class TestBoardGap:
    def test_pad_mm_no_gap(self):
        """Normal board without gap — pad_mm unchanged."""
        board = Board.generic(10, 10, pitch_mm=2.54)
        x, y = board.pad_mm(5, 3)
        assert x == pytest.approx(3 * 2.54)
        assert y == pytest.approx(5 * 2.54)

    def test_pad_mm_before_gap(self):
        """Rows before the gap are unaffected."""
        board = Board(name="t", rows=10, cols=10, pitch_mm=2.54,
                      gap_after_row=4, gap_mm=5.08)
        x, y = board.pad_mm(3, 0)
        assert y == pytest.approx(3 * 2.54)

    def test_pad_mm_at_gap_row(self):
        """The gap row itself is unaffected (gap is *after* it)."""
        board = Board(name="t", rows=10, cols=10, pitch_mm=2.54,
                      gap_after_row=4, gap_mm=5.08)
        _, y = board.pad_mm(4, 0)
        assert y == pytest.approx(4 * 2.54)

    def test_pad_mm_after_gap(self):
        """Rows after the gap are shifted by gap_mm."""
        board = Board(name="t", rows=10, cols=10, pitch_mm=2.54,
                      gap_after_row=4, gap_mm=5.08)
        _, y = board.pad_mm(5, 0)
        # row 5 normal = 5 * 2.54 = 12.70, plus gap 5.08 = 17.78
        assert y == pytest.approx(5 * 2.54 + 5.08)

    def test_e_to_f_distance_is_dip_width(self):
        """The e-to-f physical distance must be 7.62 mm (DIP IC width)."""
        board = Board(name="t", rows=10, cols=10, pitch_mm=2.54,
                      gap_after_row=4, gap_mm=5.08)
        _, y_e = board.pad_mm(4, 0)  # row e
        _, y_f = board.pad_mm(5, 0)  # row f
        assert (y_f - y_e) == pytest.approx(7.62)

    def test_height_mm_includes_gap(self):
        board = Board(name="t", rows=10, cols=10, pitch_mm=2.54,
                      gap_after_row=4, gap_mm=5.08)
        # Normal: 9 * 2.54 = 22.86, plus gap: + 5.08 = 27.94
        assert board.height_mm == pytest.approx(9 * 2.54 + 5.08)

    def test_height_mm_no_gap(self):
        board = Board.generic(10, 10, pitch_mm=2.54)
        assert board.height_mm == pytest.approx(9 * 2.54)


# ── Breadboard factory ───────────────────────────────────────────────


class TestBreadboardFactory:
    def test_full_breadboard(self):
        bb = make_breadboard("full")
        assert bb.rows == 10
        assert bb.cols == 63
        assert bb.pitch_mm == 2.54
        assert bb.gap_after_row == 4
        assert bb.gap_mm == DIP_GAP_MM

    def test_half_breadboard(self):
        bb = make_breadboard("half")
        assert bb.cols == 30

    def test_mini_breadboard(self):
        bb = make_breadboard("mini")
        assert bb.cols == 17

    def test_unknown_size(self):
        with pytest.raises(ValueError, match="Unknown breadboard size"):
            make_breadboard("huge")

    def test_default_is_full(self):
        bb = make_breadboard()
        assert bb.cols == 63


class TestRowLabels:
    def test_row_to_label(self):
        assert row_label(0) == "a"
        assert row_label(4) == "e"
        assert row_label(5) == "f"
        assert row_label(9) == "j"

    def test_label_to_row(self):
        assert label_to_row("a") == 0
        assert label_to_row("e") == 4
        assert label_to_row("f") == 5
        assert label_to_row("J") == 9  # case insensitive

    def test_out_of_range(self):
        assert row_label(10) == "10"  # fallback

    def test_invalid_label(self):
        with pytest.raises(ValueError):
            label_to_row("z")


# ── Breadboard jig ───────────────────────────────────────────────────


class TestBreadboardJig:
    """Test jig geometry without requiring CadQuery (mock-free logic tests)."""

    def test_project_on_breadboard(self):
        """A simple circuit on a breadboard — validate placement."""
        bb = make_breadboard("mini")
        project = Project(name="test_bb", board=bb)

        # LED across DIP gap: anode in row e (4), cathode in row f (5)
        led_def = ComponentDef(
            name="LED",
            pins=[
                Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
                Pin(name="K", row_offset=1, col_offset=0, pin_number="2"),
            ],
        )
        d1 = Component(ref="D1", comp_def=led_def, row=4, col=8, value="Red")
        project.add_component(d1)

        positions = d1.pin_positions()
        assert ("A", 4, 8) in positions   # row e
        assert ("K", 5, 8) in positions   # row f

        # Physical distance between anode and cathode = 7.62 mm (DIP gap)
        _, y_a = bb.pad_mm(4, 8)
        _, y_k = bb.pad_mm(5, 8)
        assert (y_k - y_a) == pytest.approx(7.62)

    def test_wire_on_breadboard(self):
        """Wire from one column to another in the same row."""
        bb = make_breadboard("mini")
        project = Project(name="test_bb", board=bb)
        wire = Wire(net="SIG", path=[(2, 3), (2, 10)])
        project.add_wire(wire)
        assert len(project.wires) == 1

    def test_perfboard_jig_not_implemented(self):
        """Perfboard jig mode should raise NotImplementedError."""
        pytest.importorskip("cadquery")
        from kiedit.export.jig3d import generate_perfboard_jig
        bb = make_breadboard("mini")
        project = Project(name="test", board=bb)
        with pytest.raises(NotImplementedError):
            generate_perfboard_jig(project)

    def test_export_jig_invalid_mode(self):
        """Unknown mode should raise ValueError."""
        pytest.importorskip("cadquery")
        from kiedit.export.jig3d import export_jig
        bb = make_breadboard("mini")
        project = Project(name="test", board=bb)
        with pytest.raises(ValueError, match="Unknown jig mode"):
            export_jig(project, "/tmp/test.stl", mode="magic")

    def test_breadboard_jig_generates_solid(self):
        """Smoke test: the breadboard jig actually builds a cadquery solid."""
        pytest.importorskip("cadquery")
        from kiedit.export.jig3d import generate_breadboard_jig
        bb = make_breadboard("mini")
        project = Project(name="test", board=bb)
        led_def = ComponentDef(
            name="LED",
            pins=[
                Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
                Pin(name="K", row_offset=0, col_offset=1, pin_number="2"),
            ],
        )
        project.add_component(
            Component(ref="D1", comp_def=led_def, row=2, col=3, value="Red")
        )
        project.add_wire(Wire(net="SIG", path=[(2, 5), (2, 8)]))
        jig = generate_breadboard_jig(project)
        assert jig.val().Volume() > 0                  # non-degenerate solid
