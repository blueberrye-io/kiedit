"""Tests for KiCad library import."""

import pytest
from pathlib import Path

from kiedit.core.library.kicad_import import (
    find_kicad_path,
    parse_footprint,
    parse_symbol_lib,
    pads_to_grid,
    apply_symbol_names,
    import_component,
    list_footprint_libraries,
    list_footprints,
    parse_sexpr,
)


# Skip all tests if KiCad is not installed
pytestmark = pytest.mark.skipif(
    find_kicad_path() is None,
    reason="KiCad not installed"
)


class TestSexprParser:
    def test_simple(self):
        result = parse_sexpr('(foo "bar" 1.23)')
        assert result == ("foo", "bar", "1.23")

    def test_nested(self):
        result = parse_sexpr('(a (b 1) (c 2))')
        assert result == ("a", ("b", "1"), ("c", "2"))

    def test_kicad_pad(self):
        s = '(pad "1" thru_hole circle (at 0 0) (size 1.6 1.6) (drill 0.8))'
        result = parse_sexpr(s)
        assert result[0] == "pad"
        assert result[1] == "1"
        assert result[2] == "thru_hole"

    def test_malformed_unclosed_raises(self):
        with pytest.raises(ValueError, match="[Mm]alformed"):
            parse_sexpr('(foo (bar 1)')          # missing closing paren

    def test_malformed_empty_raises(self):
        with pytest.raises(ValueError, match="[Mm]alformed"):
            parse_sexpr('')


class TestFootprintParsing:
    def test_dip28(self):
        kp = find_kicad_path()
        fp = kp / "footprints" / "Package_DIP.pretty" / "DIP-28_W7.62mm.kicad_mod"
        name, pads, props = parse_footprint(fp)
        assert len(pads) == 28
        assert all(p.thru_hole for p in pads)
        # Pin 1 at origin
        p1 = next(p for p in pads if p.number == "1")
        assert p1.x_mm == 0.0
        assert p1.y_mm == 0.0

    def test_resistor(self):
        kp = find_kicad_path()
        fp = kp / "footprints" / "Resistor_THT.pretty" / "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal.kicad_mod"
        name, pads, props = parse_footprint(fp)
        assert len(pads) == 2
        # 10.16mm spacing
        p2 = next(p for p in pads if p.number == "2")
        assert abs(p2.x_mm - 10.16) < 0.01


class TestGridConversion:
    def test_dip28_grid(self):
        kp = find_kicad_path()
        fp = kp / "footprints" / "Package_DIP.pretty" / "DIP-28_W7.62mm.kicad_mod"
        _, pads, _ = parse_footprint(fp)
        pins = pads_to_grid(pads)
        assert pins is not None
        assert len(pins) == 28
        # Pin 14 should be at row=13, col=0 (last left column)
        p14 = next(p for p in pins if p.pin_number == "14")
        assert p14.row_offset == 13
        assert p14.col_offset == 0
        # Pin 15 should be at row=13, col=3 (first right column, bottom)
        p15 = next(p for p in pins if p.pin_number == "15")
        assert p15.row_offset == 13
        assert p15.col_offset == 3

    def test_resistor_grid(self):
        kp = find_kicad_path()
        fp = kp / "footprints" / "Resistor_THT.pretty" / "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal.kicad_mod"
        _, pads, _ = parse_footprint(fp)
        pins = pads_to_grid(pads)
        assert pins is not None
        assert len(pins) == 2
        p2 = next(p for p in pins if p.pin_number == "2")
        assert p2.col_offset == 4  # 10.16mm / 2.54mm = 4


class TestSymbolParsing:
    def test_atmega_pins(self):
        kp = find_kicad_path()
        sym_file = kp / "symbols" / "MCU_Microchip_ATmega.kicad_sym"
        pins = parse_symbol_lib(sym_file, "ATmega328P-P")
        assert pins is not None
        assert len(pins) == 28
        # Check VCC is pin 7
        vcc = next(p for p in pins if p.number == "7")
        assert vcc.name == "VCC"


class TestFullImport:
    def test_atmega(self):
        comp = import_component(
            footprint_lib="Package_DIP",
            footprint_name="DIP-28_W7.62mm",
            symbol_lib="MCU_Microchip_ATmega",
            symbol_name="ATmega328P-P",
            name="ATmega328P",
            category="mcu",
        )
        assert comp is not None
        assert comp.pin_count == 28
        assert comp.kicad_footprint == "Package_DIP:DIP-28_W7.62mm"
        # Check pin names came from symbol
        vcc_pin = next(p for p in comp.pins if p.pin_number == "7")
        assert vcc_pin.name == "VCC"

    def test_resistor(self):
        comp = import_component(
            footprint_lib="Resistor_THT",
            footprint_name="R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
            name="Resistor",
        )
        assert comp is not None
        assert comp.pin_count == 2

    def test_nonexistent(self):
        comp = import_component(
            footprint_lib="NoSuchLib",
            footprint_name="NoSuchFP",
        )
        assert comp is None


class TestLibraryListing:
    def test_list_libraries(self):
        libs = list_footprint_libraries()
        assert len(libs) > 0
        assert "Package_DIP" in libs

    def test_list_footprints(self):
        fps = list_footprints("Package_DIP")
        assert len(fps) > 0
        assert "DIP-28_W7.62mm" in fps
