"""Tests for the ERC/DRC rule checker (kiedit/core/rules.py)."""

import pytest

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component
from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire
from kiedit.core.library.components import get_component
from kiedit.core.rules import Severity, check, format_findings
from kiedit.ui.notebook import Perfboard


def _perf(rows=12, cols=12):
    return Project(name="t", board=Board.generic(rows, cols))


def _res(proj, ref, row, col):
    comp = Component(ref=ref, comp_def=get_component("Resistor"), row=row, col=col)
    proj.add_component(comp)
    return comp


def _errors(findings):
    return [f for f in findings if f.severity is Severity.ERROR]


def _rules(findings):
    return {f.rule for f in findings}


class TestRuleChecker:
    def test_clean_design_has_no_errors(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)               # pins (0,0),(0,4)
        _res(proj, "R2", 2, 0)               # pins (2,0),(2,4)
        proj.add_wire(Wire(net="A", path=[(0, 0), (1, 0), (2, 0)]))
        proj.add_wire(Wire(net="B", path=[(0, 4), (1, 4), (2, 4)]))
        assert _errors(check(proj)) == []

    def test_short_is_an_error(self):
        proj = _perf()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 1), (0, 2)]))
        proj.add_wire(Wire(net="B", path=[(2, 1), (1, 1), (0, 1)]))   # cross same layer
        short = [f for f in check(proj) if f.rule == "short"]
        assert len(short) == 1
        assert short[0].severity is Severity.ERROR
        assert set(short[0].nets) == {"A", "B"}

    def test_fragmented_net_is_an_error(self):
        proj = _perf()
        proj.add_wire(Wire(net="GND", path=[(0, 0), (0, 1)]))
        proj.add_wire(Wire(net="GND", path=[(5, 5), (5, 6)]))         # separate piece
        split = [f for f in check(proj) if f.rule == "net_split"]
        assert len(split) == 1
        assert split[0].severity is Severity.ERROR
        assert split[0].nets == ["GND"]

    def test_dangling_pin_after_disconnect(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)
        w = Wire(net="N", path=[(0, 0), (1, 0)])
        proj.add_wire(w)
        proj.remove_wire(w)                                           # unwire pin '1'
        dangling = [f for f in check(proj) if f.rule == "dangling_pin"]
        assert any(f.component == "R1" and f.pin == "1" for f in dangling)
        assert not any(f.pin == "2" for f in dangling)                # never touched

    def test_untouched_component_is_not_dangling(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)                                        # never wired
        assert "dangling_pin" not in _rules(check(proj))

    def test_single_pin_net_is_a_warning(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)
        proj.add_wire(Wire(net="stub", path=[(0, 0), (1, 0), (2, 0)]))  # reaches R1.1 only
        stub = [f for f in check(proj) if f.rule == "single_pin_net"]
        assert stub and stub[0].severity is Severity.WARNING
        assert "stub" in stub[0].nets

    def test_wire_through_pin_is_a_warning(self):
        proj = _perf()
        _res(proj, "R2", 0, 2)                                        # pin '1' at (0,2)
        proj.add_wire(Wire(net="X", path=[(0, 0), (0, 1), (0, 2), (0, 3)]))  # through (0,2)
        thru = [f for f in check(proj) if f.rule == "wire_through_pin"]
        assert thru and thru[0].component == "R2" and thru[0].pin == "1"

    def test_daisy_chain_through_named_pin_not_flagged(self):
        # A wire that *names* a pin as a mid-point (daisy chain) clears the
        # pin's no_connect — that's intentional, not an accidental crossing.
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 2), (0, 6), "1k")
        pb.wire((0, 0), (0, 2), (0, 4), net="X")   # mid-point names R1.1 area
        assert not any(f.rule == "wire_through_pin" for f in pb.check())

    def test_format_findings(self):
        assert "No issues" in format_findings([])
        proj = _perf()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 1)]))
        proj.add_wire(Wire(net="B", path=[(1, 0), (0, 1)]))           # short at (0,1)
        report = format_findings(check(proj))
        assert "error" in report and "short" in report


class TestNotebookCheck:
    def test_pb_check_clean_after_autoroute(self):
        pb = Perfboard(14, 14)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.place("R2", (4, 0), (4, 4), "2k")
        pb.connect((0, 0), (4, 0), net="A")
        pb.connect((0, 4), (4, 4), net="B")
        pb.autoroute()
        assert _errors(pb.check()) == []

    def test_connect_without_route_dangles(self):
        # connect() declares intent; without an actual wire the pin is floating.
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.connect((0, 0), (5, 5), net="x")          # intent on R1.1, no wire yet
        dangling = [f for f in pb.check() if f.rule == "dangling_pin"]
        assert any(f.pin == "1" for f in dangling)

    def test_no_connect_silences_dangling(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.connect((0, 4), (5, 5), net="x")          # declares intent on R1.2
        assert any(f.pin == "2" for f in pb.check()
                   if f.rule == "dangling_pin")       # → dangling
        pb.no_connect("R1.2")
        assert not any(f.pin == "2" for f in pb.check()
                       if f.rule == "dangling_pin")    # silenced

    def test_no_connect_by_pin_number(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        pb.no_connect("U1.1")                         # by pin number
        comp = pb.project.components[0]
        name1 = next(p.name for p in comp.comp_def.pins if p.pin_number == "1")
        assert name1 in comp.no_connect

    def test_no_connect_unknown_raises(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        with pytest.raises(ValueError, match="not found"):
            pb.no_connect("R9.1")
        with pytest.raises(ValueError, match="not found"):
            pb.no_connect("R1.99")


class TestPowerSanity:
    def test_unconnected_power_pin_warns(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")          # VCC/GND never wired
        pins = {f.pin for f in pb.check() if f.rule == "power_unconnected"}
        assert "VCC" in pins and "GND" in pins

    def test_power_check_can_be_disabled(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        assert not any(f.rule == "power_unconnected"
                       for f in pb.check(power=False))

    def test_connected_power_pin_not_warned(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        pb.wire("U1.VCC", (10, 10), net="VCC")       # actually connect VCC
        warned = {f.pin for f in pb.check() if f.rule == "power_unconnected"}
        assert "VCC" not in warned and "GND" in warned

    def test_decoupling_off_by_default_on_when_enabled(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        assert not any(f.rule == "decoupling_missing" for f in pb.check())
        assert any(f.rule == "decoupling_missing" and f.component == "U1"
                   for f in pb.check(decoupling=True))

    def test_decoupling_present_no_warning(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")          # power pins at col 0 / col 3
        pb.place("C1", (0, 5), (0, 7), "100nF")      # cap right next to them
        assert not any(f.rule == "decoupling_missing" and f.component == "U1"
                       for f in pb.check(decoupling=True))


class TestExportGate:
    def _shorted(self):
        proj = _perf()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 1)]))
        proj.add_wire(Wire(net="B", path=[(1, 0), (0, 1)]))   # short at (0,1)
        return proj

    def test_short_blocks_export(self, tmp_path):
        from kiedit.core.rules import RuleCheckError
        from kiedit.export.kicad import export_kicad_project
        with pytest.raises(RuleCheckError):
            export_kicad_project(self._shorted(), tmp_path)

    def test_strict_false_exports_anyway(self, tmp_path):
        from kiedit.export.kicad import export_kicad_project
        project_dir = export_kicad_project(self._shorted(), tmp_path, strict=False)
        assert (project_dir / "t.kicad_pcb").exists()

    def test_export_uses_physical_netlist(self):
        # Two resistor pins joined by one wire → one shared net id in the PCB.
        from kiedit.export.kicad.pcb_export import KiCadPcbExporter
        proj = _perf()
        _res(proj, "R1", 0, 0)                                 # pins (0,0),(0,4)
        proj.add_wire(Wire(net="VCC", path=[(0, 0), (1, 0), (1, 4), (0, 4)]))
        content = KiCadPcbExporter(proj)._generate()
        assert '(net 1 "VCC")' in content                      # declared once
        assert content.count('"VCC"') == 3                     # 1 decl + 2 pads
