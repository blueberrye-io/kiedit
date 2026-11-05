"""Tests for the geometric netlist (Project.netlist) and per-pin no-connect."""

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component
from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire
from kiedit.core.library.boards.breadboard import make_breadboard
from kiedit.core.library.components import get_component
from kiedit.persistence.project_io import save_project, load_project
from kiedit.ui.notebook import Perfboard


def _perf(rows=10, cols=10):
    return Project(name="t", board=Board.generic(rows, cols))


def _res(proj, ref, row, col):
    """Place a Resistor (pins '1' at offset 0, '2' at offset +4 cols)."""
    comp = Component(ref=ref, comp_def=get_component("Resistor"), row=row, col=col)
    proj.add_component(comp)
    return comp


# ── Physical netlist (union-find) ───────────────────────────────────


class TestNetlist:
    def test_pins_joined_by_wire_are_one_net(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)                       # pins (0,0) and (0,4)
        proj.add_wire(Wire(net="N", path=[(0, 0), (1, 0), (1, 4), (0, 4)],
                           layer="B.Cu"))
        nl = proj.netlist()
        assert nl.net_at(0, 0) is nl.net_at(0, 4)    # same physical net
        assert nl.is_pin_connected("R1", "1")
        assert nl.is_pin_connected("R1", "2")
        assert nl.net_of_pin("R1", "1").declared == {"N"}

    def test_lone_pin_is_not_connected(self):
        proj = _perf()
        _res(proj, "R1", 0, 0)
        nl = proj.netlist()
        assert not nl.is_pin_connected("R1", "1")
        assert not nl.is_pin_connected("R1", "2")

    def test_same_layer_crossing_is_a_short(self):
        proj = _perf()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 1), (0, 2)], layer="B.Cu"))
        proj.add_wire(Wire(net="B", path=[(2, 1), (1, 1), (0, 1)], layer="B.Cu"))
        nl = proj.netlist()
        shorts = nl.shorts()
        assert len(shorts) == 1
        assert shorts[0].declared == {"A", "B"}

    def test_jumper_crossing_on_other_layer_is_not_a_short(self):
        proj = _perf()
        proj.add_wire(Wire(net="A", path=[(0, 0), (0, 1), (0, 2)], layer="B.Cu"))
        proj.add_wire(Wire(net="B", path=[(2, 1), (1, 1), (0, 1)], layer="F.Cu"))
        nl = proj.netlist()
        assert nl.shorts() == []
        assert nl.net_at(0, 0) is not nl.net_at(2, 1)   # genuinely separate

    def test_via_same_net_both_layers_stays_one_net(self):
        proj = _perf()
        proj.add_wire(Wire(net="N", path=[(0, 0), (0, 1), (0, 2)], layer="B.Cu"))
        proj.add_wire(Wire(net="N", path=[(0, 2), (0, 3), (0, 4)], layer="F.Cu"))
        nl = proj.netlist()
        assert nl.net_at(0, 0) is nl.net_at(0, 4)       # joined through the via

    def test_same_net_unsoldered_crossing_does_not_join(self):
        # Two pieces of the same net crossing at (1,1) with *interior* holes
        # on both layers: no wire end is soldered there, so the hole conducts
        # nothing — the net must still read as fragmented.
        proj = _perf()
        proj.add_wire(Wire(net="N", path=[(1, 0), (1, 1), (1, 2)], layer="B.Cu"))
        proj.add_wire(Wire(net="N", path=[(0, 1), (1, 1), (2, 1)], layer="F.Cu"))
        nl = proj.netlist()
        frags = nl.fragments()
        assert "N" in frags and len(frags["N"]) == 2

    def test_fragmented_net_is_reported(self):
        proj = _perf()
        proj.add_wire(Wire(net="GND", path=[(0, 0), (0, 1)], layer="B.Cu"))
        proj.add_wire(Wire(net="GND", path=[(5, 5), (5, 6)], layer="B.Cu"))
        frags = proj.netlist().fragments()
        assert "GND" in frags and len(frags["GND"]) == 2

    def test_breadboard_strip_connects_holes(self):
        proj = Project(name="bb", board=make_breadboard("mini"))
        _res(proj, "R1", 2, 0)                           # pin '1' at (2,0), col-0 strip
        proj.add_wire(Wire(net="X", path=[(0, 0), (0, 1)], layer="B.Cu"))
        nl = proj.netlist()
        assert nl.net_at(2, 0) is nl.net_at(0, 0)        # joined by the strip
        assert nl.is_pin_connected("R1", "1")
        assert not nl.is_pin_connected("R1", "2")        # other strip, untouched


# ── Per-pin no-connect state ────────────────────────────────────────


class TestNoConnect:
    def test_placed_component_starts_all_nc(self):
        proj = _perf()
        r1 = _res(proj, "R1", 0, 0)
        assert r1.no_connect == {"1", "2"}

    def test_wire_endpoint_clears_nc(self):
        proj = _perf()
        r1 = _res(proj, "R1", 0, 0)
        proj.add_wire(Wire(net="N", path=[(0, 0), (1, 0)]))   # endpoint on pin '1'
        assert r1.no_connect == {"2"}

    def test_dangling_pin_after_disconnect(self):
        # The scenario the model is built for: a pin wired and then unwired is
        # dangling (intent persists), not an intentional open.
        proj = _perf()
        r1 = _res(proj, "R1", 0, 0)
        w = Wire(net="N", path=[(0, 0), (1, 0)])
        proj.add_wire(w)
        proj.remove_wire(w)                              # delete the connection
        assert "1" not in r1.no_connect                 # intent stays cleared
        assert not proj.netlist().is_pin_connected("R1", "1")   # physically open

    def test_never_touched_pin_stays_nc(self):
        proj = _perf()
        r1 = _res(proj, "R1", 0, 0)
        proj.add_wire(Wire(net="N", path=[(0, 0), (1, 0)]))   # only pin '1'
        assert "2" in r1.no_connect                     # pin '2' never touched

    def test_connect_records_intent_before_autoroute(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.connect((0, 0), (5, 5), net="x")             # names (0,0) = R1 pin '1'
        comp = pb.project.components[0]
        assert "1" not in comp.no_connect               # captured, no wire yet
        assert "2" in comp.no_connect

    def test_no_connect_survives_save_load(self, tmp_path):
        proj = _perf()
        _res(proj, "R1", 0, 0)
        proj.add_wire(Wire(net="N", path=[(0, 0), (1, 0)]))   # clears pin '1'
        path = tmp_path / "x.kiedit"
        save_project(proj, path)
        loaded = load_project(path)
        assert loaded.components[0].no_connect == {"2"}
