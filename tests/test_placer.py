"""Tests for the placement optimizer (core/placer.py) and net labels."""

from collections import Counter

import pytest

from kiedit.core.placer import (
    PlaceNet,
    PlacementTrace,
    _footprint,
    hpwl,
    optimize_placement,
)
from kiedit.ui.notebook import Perfboard


def _scattered_555():
    """NE555 centred (fixed) with R1/R2/C1 flung to the corners."""
    pb = Perfboard(20, 24)
    pb.place_lib("U1", (8, 10), "NE555")
    pb.place("R1", (0, 0), (0, 4), "1k")
    pb.place("R2", (19, 20), (19, 22), "10k")
    pb.place("C1", (0, 22), (0, 23), "100nF")
    pb.net("GND", "U1.GND", "R1.1", "C1.2")
    pb.net("VCC", "U1.VCC", "R2.1", "C1.1")
    pb.net("out", "U1.OUT", "R1.2")
    pb.net("trig", "U1.TRIG", "R2.2")
    return pb


def _final_positions(pb):
    return {c.ref: (c.row, c.col, c.rotation) for c in pb.project.components}


def _has_body_overlap(pb):
    occ = Counter()
    for c in pb.project.components:
        for h in _footprint(c, c.row, c.col, c.rotation):
            occ[h] += 1
    return any(n > 1 for n in occ.values())


class TestOptimizer:
    def test_reduces_hpwl(self):
        pb = _scattered_555()
        nets = pb._place_nets()
        before = hpwl(nets)
        optimize_placement(pb.project, nets, fixed={"U1"}, seed=1)
        assert hpwl(nets) < before / 2          # large, robust improvement

    def test_part_with_two_pins_on_one_net(self):
        """Such a net's old length was counted twice, so bad moves passed."""
        total = 0
        for seed in range(5):
            pb = Perfboard(20, 24)
            pb.place_lib("U1", (8, 10), "CD4017")
            pb.place("R1", (0, 0), (0, 4), "1k")
            pb.net("GND", "U1.VSS", "U1.CLK_INH", "R1.1")
            total += optimize_placement(pb.project, pb._place_nets(), seed=seed)
        assert total <= 5 * 9       # U1 alone spans 7, R1 needs at least 1 more

    def test_fixed_component_does_not_move(self):
        pb = _scattered_555()
        optimize_placement(pb.project, pb._place_nets(), fixed={"U1"}, seed=1)
        u1 = next(c for c in pb.project.components if c.ref == "U1")
        assert (u1.row, u1.col) == (8, 10)

    def test_no_body_overlap(self):
        pb = _scattered_555()
        optimize_placement(pb.project, pb._place_nets(), fixed={"U1"}, seed=3)
        assert not _has_body_overlap(pb)

    def test_stays_on_board(self):
        pb = _scattered_555()
        optimize_placement(pb.project, pb._place_nets(), fixed={"U1"}, seed=5)
        for c in pb.project.components:
            for _n, r, col in c.pin_positions():
                assert pb.project.board.in_bounds(r, col)

    def test_deterministic(self):
        a, b = _scattered_555(), _scattered_555()
        optimize_placement(a.project, a._place_nets(), fixed={"U1"}, seed=7)
        optimize_placement(b.project, b._place_nets(), fixed={"U1"}, seed=7)
        assert _final_positions(a) == _final_positions(b)

    def test_records_trace_snapshots(self):
        pb = _scattered_555()
        tr = PlacementTrace()
        optimize_placement(pb.project, pb._place_nets(), fixed={"U1"},
                           seed=1, epochs=20, trace=tr)
        assert len(tr) >= 20                     # first + per-epoch
        assert tr.snapshots[-1].cost < tr.snapshots[0].cost

    def test_no_nets_is_noop(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4))
        # no net() declared
        cost = optimize_placement(pb.project, [], fixed=set(), seed=1)
        assert cost == 0.0


class TestNetLabels:
    def test_net_label_routes(self):
        pb = Perfboard(10, 14)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.place("R2", (4, 0), (4, 4), "2k")
        pb.net("sig", "R1.2", "R2.1")
        pb.autoroute()
        assert any(w.net == "sig" for w in pb.project.wires)

    def test_net_needs_a_pin(self):
        pb = Perfboard(10, 10)
        with pytest.raises(ValueError, match="at least one"):
            pb.net("x")

    def test_labels_accumulate_and_persist_through_autoroute(self):
        pb = Perfboard(10, 14)
        pb.place("R1", (0, 0), (0, 4))
        pb.place("R2", (4, 0), (4, 4))
        pb.net("n", "R1.1")
        pb.net("n", "R2.1")            # same name accumulates
        assert len(pb._labels["n"]) == 2
        pb.autoroute()
        assert pb._labels["n"]         # labels persist (unlike _pending)


class TestAutoplace:
    def test_places_and_routes(self):
        pb = _scattered_555()
        before = hpwl(pb._place_nets())
        pb.autoplace(fixed=["U1"], seed=1)
        assert hpwl(pb._place_nets()) < before
        assert len(pb.project.wires) > 0          # re-routed
        assert pb._place_trace is not None and len(pb._place_trace) > 0

    def test_needs_logical_nets(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4))
        with pytest.raises(ValueError, match="logical nets"):
            pb.autoplace()

    def test_mixes_labels_and_drawn_wires(self):
        # Some connectivity by net() label, some by a hand-drawn wire — both
        # must drive placement AND be re-routed (KiCad-style mixed schematic).
        pb = Perfboard(16, 20)
        pb.place_lib("U1", (6, 8), "NE555")
        pb.place("R1", (0, 0), (0, 4), "1k")     # far away, label-connected
        pb.place("R2", (15, 16), (15, 18), "2k")  # far away, wire-connected
        pb.net("a", "U1.OUT", "R1.1")            # label
        pb.wire("U1.TRIG", "R2.1", net="b")      # drawn wire
        nets = {n.name: n for n in pb._place_nets()}
        assert "a" in nets and "b" in nets       # both seen by the placer
        assert any(c.ref == "R2" for n in nets.values()
                   for (c, _p) in n.pins)        # wire's pin captured
        pb.autoplace(fixed=["U1"], seed=1)
        routed = {w.net for w in pb.project.wires}
        assert {"a", "b"} <= routed              # both re-routed

    def test_routed_design_is_clean(self):
        from kiedit.core.rules import Severity, check
        pb = _scattered_555()
        pb.autoplace(fixed=["U1"], seed=1)
        errors = [f for f in check(pb.project) if f.severity is Severity.ERROR]
        assert errors == []


class TestPlacementTimeline:
    def test_combined_timeline_opens_with_moves(self):
        pb = _scattered_555()
        pb.autoplace(fixed=["U1"], seed=1)
        tl = pb.timeline(pacing="segment")
        kinds = [s.kind for s in tl]
        assert kinds[0] == "move"                 # settling first
        assert "route" in kinds                   # then wiring
        assert kinds[-1] == "final"
        # move frames carry components but no wires
        first = tl.steps[0]
        assert first.project.components and not first.project.wires
