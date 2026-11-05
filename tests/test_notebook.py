"""Tests for the Jupyter notebook API and SVG rendering."""

import pytest

from kiedit.ui.notebook import Breadboard, Perfboard, parse_addr, fmt_addr


# ── Address parsing ──────────────────────────────────────────────────


class TestParseAddr:
    def test_simple(self):
        assert parse_addr("a1") == (0, 0)
        assert parse_addr("a2") == (0, 1)
        assert parse_addr("e15") == (4, 14)
        assert parse_addr("j30") == (9, 29)

    def test_case_insensitive(self):
        assert parse_addr("A5") == (0, 4)
        assert parse_addr("E10") == (4, 9)

    def test_whitespace(self):
        assert parse_addr("  a3  ") == (0, 2)

    def test_tuple_passthrough(self):
        assert parse_addr((5, 10)) == (5, 10)

    def test_invalid_no_letter(self):
        with pytest.raises(ValueError, match="Invalid address"):
            parse_addr("123")

    def test_invalid_no_number(self):
        with pytest.raises(ValueError, match="Invalid address"):
            parse_addr("a")

    def test_invalid_empty(self):
        with pytest.raises(ValueError, match="Invalid address"):
            parse_addr("")


class TestFmtAddr:
    def test_roundtrip(self):
        assert fmt_addr(0, 0) == "a1"
        assert fmt_addr(4, 14) == "e15"
        assert fmt_addr(9, 29) == "j30"

    def test_parse_fmt_roundtrip(self):
        for addr in ("a1", "e15", "j30"):
            r, c = parse_addr(addr)
            assert fmt_addr(r, c) == addr


# ── Breadboard API ───────────────────────────────────────────────────


class TestBreadboard:
    def test_create(self):
        bb = Breadboard("mini")
        assert bb._board.rows == 10
        assert bb._board.cols == 17

    def test_place_component(self):
        bb = Breadboard("mini")
        bb.place("R1", "a3", "a7", "100k")
        assert len(bb._project.components) == 1
        comp = bb._project.components[0]
        assert comp.ref == "R1"
        assert comp.value == "100k"
        assert comp.row == 0   # row a
        assert comp.col == 2   # col 3 (1-based → 0-based)

    def test_place_returns_self(self):
        bb = Breadboard("mini")
        result = bb.place("R1", "a3", "a7", "100k")
        assert result is bb

    def test_wire(self):
        bb = Breadboard("mini")
        bb.wire("a3", "b3", "b7", color="red", net="VCC")
        assert len(bb._project.wires) == 1
        wire = bb._project.wires[0]
        assert wire.path == [(0, 2), (1, 2), (1, 6)]
        assert wire.net == "VCC"
        assert bb._wire_colors == ["red"]

    def test_wire_auto_net(self):
        bb = Breadboard("mini")
        bb.wire("a1", "a5")
        assert bb._project.wires[0].net == "N1"

    def test_wire_needs_two_points(self):
        bb = Breadboard("mini")
        with pytest.raises(ValueError, match="at least 2"):
            bb.wire("a1")

    def test_wire_returns_self(self):
        bb = Breadboard("mini")
        result = bb.wire("a1", "a5")
        assert result is bb

    def test_remove_component(self):
        bb = Breadboard("mini")
        bb.place("R1", "a3", "a7", "100k")
        bb.remove("R1")
        assert len(bb._project.components) == 0

    def test_info(self):
        bb = Breadboard("mini")
        bb.place("R1", "a3", "a7", "100k")
        bb.wire("a7", "b7", color="green")
        info = bb.info()
        assert "R1" in info
        assert "100k" in info
        assert "green" in info

    def test_repr(self):
        bb = Breadboard("mini")
        bb.place("R1", "a1", "a5", "10k")
        r = repr(bb)
        assert "1 components" in r
        assert "0 wires" in r

    def test_reject_out_of_bounds(self):
        bb = Breadboard("mini")  # 10×17
        with pytest.raises(ValueError):
            bb.place("R1", "a1", "a20", "10k")  # col 20 > 17


# ── SVG rendering ────────────────────────────────────────────────────


class TestSVGRender:
    def test_empty_board_svg(self):
        bb = Breadboard("mini")
        svg = bb._render_svg()
        assert svg.startswith("<svg")
        assert svg.endswith("</svg>")
        assert "circle" in svg  # pads

    def test_svg_has_component(self):
        bb = Breadboard("mini")
        bb.place("R1", "a3", "a7", "100k")
        svg = bb._render_svg()
        assert "R1" in svg
        assert "100k" in svg

    def test_svg_has_wire(self):
        bb = Breadboard("mini")
        bb.wire("a1", "a5", color="red")
        svg = bb._render_svg()
        assert "polyline" in svg
        assert "#e53935" in svg  # red colour

    def test_svg_has_row_labels(self):
        bb = Breadboard("mini")
        svg = bb._render_svg()
        assert ">a<" in svg
        assert ">j<" in svg

    def test_svg_has_col_labels(self):
        bb = Breadboard("mini")
        svg = bb._render_svg()
        assert ">1<" in svg  # first column

    def test_svg_has_gap(self):
        bb = Breadboard("mini")
        svg = bb._render_svg()
        # Gap stripe should be rendered (board has gap_after_row)
        # The gap background rect has GAP_BG colour
        assert "#ebe4d4" in svg

    def test_repr_svg(self):
        bb = Breadboard("mini")
        svg = bb._repr_svg_()
        assert "<svg" in svg


# ── Perfboard ────────────────────────────────────────────────────────


class TestPerfboard:
    def test_create(self):
        pb = Perfboard(20, 30)
        assert pb._board.rows == 20
        assert pb._board.cols == 30
        assert pb._board.gap_after_row is None

    def test_place_with_tuples(self):
        pb = Perfboard(20, 30)
        pb.place("R1", (2, 3), (2, 7), "10k")
        assert len(pb._project.components) == 1

    def test_place_with_letters(self):
        pb = Perfboard(20, 30)
        pb.place("R1", "c4", "c8", "10k")
        assert pb._project.components[0].row == 2

    def test_svg_no_gap(self):
        pb = Perfboard(10, 10)
        svg = pb._render_svg()
        # No gap stripe colour
        assert "#ebe4d4" not in svg


# ── Export ───────────────────────────────────────────────────────────


class TestExport:
    def test_export_svg(self, tmp_path):
        bb = Breadboard("mini")
        bb.place("R1", "a1", "a5", "10k")
        out = bb.export_svg(str(tmp_path / "test.svg"))
        from pathlib import Path
        content = Path(out).read_text()
        assert "<svg" in content
        assert "R1" in content
