"""Tests for the grid-based autorouter."""

import random

import pytest

from kiedit.core import native
from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, ComponentDef, Pin
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards.generic import make_generic
from kiedit.core.library.components import get_component
from kiedit.core.netlist import build_netlist
from kiedit.core.router import find_path, _solder_taps, route_net, autoroute, Router
from kiedit.core.route_trace import EventKind, RouteTrace
from kiedit.ui.notebook import Breadboard, Perfboard


def _board(rows=10, cols=10):
    return make_generic(rows, cols, pitch_mm=2.54, name="Test")


def _project(rows=10, cols=10):
    return Project(name="test", board=_board(rows, cols))


# ── find_path ───────────────────────────────────────────────────────


class TestFindPath:
    def test_straight_horizontal(self):
        board = _board()
        path = find_path(board, (0, 0), (0, 5), set())
        assert path is not None
        assert path[0] == (0, 0)
        assert path[-1] == (0, 5)
        assert len(path) == 6

    def test_straight_vertical(self):
        board = _board()
        path = find_path(board, (0, 0), (5, 0), set())
        assert path is not None
        assert len(path) == 6

    def test_same_point(self):
        board = _board()
        path = find_path(board, (3, 3), (3, 3), set())
        assert path == [(3, 3)]

    def test_avoids_obstacles(self):
        board = _board()
        obstacles = {(0, 1), (0, 2), (0, 3)}
        path = find_path(board, (0, 0), (0, 4), obstacles)
        assert path is not None
        assert path[0] == (0, 0)
        assert path[-1] == (0, 4)
        for p in path:
            assert p not in obstacles

    def test_no_path_when_blocked(self):
        board = _board(3, 3)
        obstacles = {(0, 1), (1, 0), (1, 1)}
        path = find_path(board, (0, 0), (2, 2), obstacles)
        assert path is None

    def test_start_end_not_blocked(self):
        board = _board()
        obstacles = {(0, 0), (0, 5)}
        path = find_path(board, (0, 0), (0, 5), obstacles)
        assert path is not None
        assert path[0] == (0, 0)
        assert path[-1] == (0, 5)

    def test_manhattan_only(self):
        board = _board()
        path = find_path(board, (0, 0), (3, 3), set())
        assert path is not None
        for i in range(len(path) - 1):
            r1, c1 = path[i]
            r2, c2 = path[i + 1]
            assert abs(r1 - r2) + abs(c1 - c2) == 1

    def test_shortest_path(self):
        board = _board()
        path = find_path(board, (0, 0), (3, 4), set())
        assert path is not None
        assert len(path) == 3 + 4 + 1


def _bends(path):
    """Count direction changes along a path."""
    dirs = [(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
            for i in range(len(path) - 1)]
    return sum(1 for i in range(len(dirs) - 1) if dirs[i] != dirs[i + 1])


class TestBendPenalty:
    def test_penalty_straightens_route(self):
        board = _board()
        # Diagonal target needs at least one bend; with a penalty the
        # router should use exactly one (an L), not a staircase.
        straight = find_path(board, (0, 0), (4, 4), set(), bend_penalty=5)
        assert straight is not None
        assert _bends(straight) == 1

    def test_penalty_keeps_path_shortest(self):
        board = _board()
        path = find_path(board, (0, 0), (3, 4), set(), bend_penalty=5)
        assert path is not None
        assert len(path) == 3 + 4 + 1  # still a shortest path

    def test_cell_cost_diverts_route(self):
        board = _board()
        # Make the straight row-0 corridor expensive → detour off it.
        expensive = {(0, c): 50.0 for c in range(1, 5)}
        path = find_path(board, (0, 0), (0, 5), set(), cell_cost=expensive)
        assert path is not None
        assert path[0] == (0, 0) and path[-1] == (0, 5)
        assert any(r != 0 for r, _ in path)  # left the costly row


# ── route_net ───────────────────────────────────────────────────────


class TestRouteNet:
    def test_two_pads(self):
        board = _board()
        wires = route_net(board, [(0, 0), (0, 5)], set(), "VCC")
        assert len(wires) == 1
        assert wires[0].net == "VCC"
        endpoints = {wires[0].path[0], wires[0].path[-1]}
        assert endpoints == {(0, 0), (0, 5)}

    def test_three_pads_mst(self):
        board = _board()
        pads = [(0, 0), (0, 5), (5, 0)]
        wires = route_net(board, pads, set(), "GND")
        assert len(wires) == 2
        all_points = set()
        for w in wires:
            all_points.update(w.path)
        for p in pads:
            assert p in all_points

    def test_single_pad_no_wire(self):
        board = _board()
        wires = route_net(board, [(3, 3)], set(), "X")
        assert wires == []

    def test_raises_when_blocked(self):
        board = _board(3, 3)
        obstacles = {(0, 1), (1, 0), (1, 1), (1, 2), (2, 1)}
        with pytest.raises(ValueError, match="no path"):
            route_net(board, [(0, 0), (2, 2)], obstacles, "fail")


# ── autoroute ───────────────────────────────────────────────────────


class TestAutoroute:
    def test_single_net(self):
        proj = _project()
        connections = {"VCC": [(0, 0), (0, 9)]}
        wires = autoroute(proj, connections)
        assert len(wires) == 1
        assert len(proj.wires) == 1

    def test_multiple_nets(self):
        proj = _project()
        connections = {
            "VCC": [(0, 0), (0, 9)],
            "GND": [(9, 0), (9, 9)],
        }
        wires = autoroute(proj, connections)
        assert len(wires) == 2
        nets = {w.net for w in wires}
        assert nets == {"VCC", "GND"}

    def test_avoids_component_pins(self):
        proj = _project()
        comp_def = ComponentDef(
            name="Blocker",
            pins=[
                Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
                Pin(name="2", row_offset=0, col_offset=1, pin_number="2"),
            ],
        )
        proj.add_component(Component(ref="X1", comp_def=comp_def, row=0, col=4))
        connections = {"sig": [(0, 0), (0, 9)]}
        wires = autoroute(proj, connections)
        assert len(wires) == 1
        for r, c in wires[0].path:
            if (r, c) not in [(0, 0), (0, 9)]:
                assert (r, c) not in {(0, 4), (0, 5)}

    def test_routes_around_existing_wires(self):
        proj = _project(12, 12)
        proj.add_wire(Wire(net="existing", path=[(5, c) for c in range(10)]))
        connections = {"cross": [(0, 5), (9, 5)]}
        wires = autoroute(proj, connections)
        assert len(wires) == 1
        path_set = set(wires[0].path)
        for c in range(10):
            if (5, c) not in {(0, 5), (9, 5)}:
                assert (5, c) not in path_set

    def test_with_library_components(self):
        proj = _project(20, 20)
        ne555 = get_component("NE555")
        proj.add_component(Component(ref="U1", comp_def=ne555, row=2, col=5))
        r_def = get_component("Resistor")
        proj.add_component(Component(ref="R1", comp_def=r_def, row=0, col=0))
        connections = {"VCC": [(0, 0), (2, 8)]}
        wires = autoroute(proj, connections)
        assert len(wires) == 1


# ── Event trace ─────────────────────────────────────────────────────


class TestRouteTrace:
    def test_emits_lifecycle_events(self):
        proj = _project()
        connections = {"VCC": [(0, 0), (0, 9)]}
        trace = RouteTrace()
        autoroute(proj, connections, trace=trace)

        kinds = [e.kind for e in trace.events]
        assert EventKind.NET_STARTED in kinds
        assert EventKind.WIRE_ADDED in kinds
        assert EventKind.NET_ROUTED in kinds
        assert kinds[-1] == EventKind.ROUTE_COMPLETE

    def test_wire_added_carries_path_and_layer(self):
        proj = _project()
        autoroute(proj, {"VCC": [(0, 0), (0, 9)]}, layer="B.Cu", trace=(t := RouteTrace()))
        added = t.of_kind(EventKind.WIRE_ADDED)
        assert len(added) == 1
        assert added[0].net == "VCC"
        assert added[0].layer == "B.Cu"
        assert {added[0].path[0], added[0].path[-1]} == {(0, 0), (0, 9)}

    def test_seq_is_monotonic(self):
        proj = _project()
        autoroute(proj, {"A": [(0, 0), (0, 9)], "B": [(9, 0), (9, 9)]},
                  trace=(t := RouteTrace()))
        seqs = [e.seq for e in t.events]
        assert seqs == sorted(seqs)
        assert seqs == list(range(len(seqs)))

    def test_failed_net_emits_net_failed(self):
        board = _board(3, 3)
        proj = Project(name="x", board=board)
        # Wall off the only paths between (0,0) and (2,2)
        proj.add_wire(Wire(net="wall", path=[(0, 1), (1, 1), (2, 1)]))
        router = Router(board)
        router.seed_obstacles(proj)
        with pytest.raises(ValueError):
            router.route({"fail": [(0, 0), (2, 2)]})
        assert router.trace.of_kind(EventKind.NET_FAILED)

    def test_router_class_returns_wires_without_mutating_project(self):
        proj = _project()
        router = Router(proj.board)
        router.seed_obstacles(proj)
        wires = router.route({"VCC": [(0, 0), (0, 9)]})
        assert len(wires) == 1
        assert len(proj.wires) == 0  # Router.route() does not add to project


# ── Negotiated congestion (rip-up & reroute) ────────────────────────


def _layer_cells(wires, net):
    """All (point, layer) the net occupies — for layer-aware overlap checks."""
    return {(p, w.layer) for w in wires if w.net == net for p in w.path}


class TestNegotiatedCongestion:
    def test_resolves_contended_corridor(self):
        # A wants row 1 straight across; B must cross row 1 at col 2.
        # They contend — negotiated routing separates them (a detour or a
        # jumper), so both route with no same-layer short.
        board = _board(3, 8)
        proj = Project(name="x", board=board)
        router = Router(board)
        router.seed_obstacles(proj)
        wires = router.route({
            "A": [(1, 0), (1, 5)],
            "B": [(0, 2), (2, 2)],
        })
        a, b = _layer_cells(wires, "A"), _layer_cells(wires, "B")
        assert a and b
        assert a.isdisjoint(b)        # no hole shared on the same layer
        # It actually had to negotiate (more than the first pass).
        assert router.trace.iterations > 1
        assert router.trace.of_kind(EventKind.WIRE_REROUTED)

    def test_crossing_resolved_with_jumper(self):
        # The two grid "diameters" on a 3x3 must cross — impossible on one
        # layer, so the router lifts one net onto the jumper layer.
        board = _board(3, 3)
        proj = Project(name="x", board=board)
        router = Router(board)
        router.seed_obstacles(proj)
        wires = router.route({
            "A": [(1, 0), (1, 2)],
            "B": [(0, 1), (2, 1)],
        })
        layers = {w.layer for w in wires}
        assert "F.Cu" in layers and "B.Cu" in layers   # both layers used
        # The crossing hole is shared, but on different layers (no short).
        assert _layer_cells(wires, "A").isdisjoint(_layer_cells(wires, "B"))
        crossing = {(1, 1)}
        a_pts = {p for w in wires if w.net == "A" for p in w.path}
        b_pts = {p for w in wires if w.net == "B" for p in w.path}
        assert crossing <= a_pts and crossing <= b_pts  # they do cross

    def test_shared_pad_is_a_junction_not_a_short(self):
        # Two nets that both list pad (2,2) as a terminal are the same node
        # declared in two connect() calls — meeting there is fine, not a
        # short, so routing must succeed.
        board = _board(6, 6)
        proj = Project(name="x", board=board)
        router = Router(board)
        router.seed_obstacles(proj)
        wires = router.route({
            "a": [(2, 2), (0, 0)],
            "b": [(2, 2), (5, 5)],
        })
        assert {w.net for w in wires} == {"a", "b"}

    def test_routing_through_foreign_pad_is_a_short(self):
        # But a net may not pass *through* another net's pad if it is not
        # also its own terminal — that is a real short (here unavoidable).
        board = _board(3, 3)
        proj = Project(name="x", board=board)
        router = Router(board, num_layers=1)
        router.seed_obstacles(proj)
        with pytest.raises(ValueError):
            router.route({"a": [(1, 0), (1, 2)], "b": [(0, 1), (2, 1)]})

    def test_single_layer_router_cannot_cross(self):
        # With the jumper layer disabled, the same crossing is unroutable.
        board = _board(3, 3)
        proj = Project(name="x", board=board)
        router = Router(board, num_layers=1)
        router.seed_obstacles(proj)
        with pytest.raises(ValueError, match="jumper|crossing"):
            router.route({
                "A": [(1, 0), (1, 2)],
                "B": [(0, 1), (2, 1)],
            })

    def test_steiner_tree_branches_off_pads(self):
        # Three terminals in a T.  A pad-only MST connects (0,0)-(0,4) then
        # routes (4,2) to the nearest *pad* → 4 + 6 = 10 steps.  The Steiner
        # heuristic lets the branch tap the trunk at (0,2), a non-pad hole →
        # 4 + 4 = 8 steps.
        board = _board(5, 5)
        proj = Project(name="x", board=board)
        router = Router(board)
        router.seed_obstacles(proj)
        wires = router.route({"N": [(0, 0), (0, 4), (4, 2)]})

        assert sum(len(w.path) - 1 for w in wires) == 8   # Steiner, not 10

        junction = (0, 2)
        assert junction not in {(0, 0), (0, 4), (4, 2)}    # it's a Steiner point
        meeting = [w for w in wires if junction in w.path]
        assert len(meeting) >= 2                           # trunk + branch meet there


# ── Notebook integration ────────────────────────────────────────────


class TestNotebookConnect:
    def test_connect_and_autoroute(self):
        pb = Perfboard(10, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.place("R2", (4, 0), (4, 4), "2k")
        pb.connect((0, 4), (4, 0), net="sig")
        pb.autoroute()
        assert len(pb.project.wires) == 1
        assert pb.project.wires[0].net == "sig"

    def test_connect_with_grid_addresses(self):
        bb = Breadboard("half")
        bb.place("R1", "a1", "a5", "1k")
        bb.connect("a5", "a10", net="VCC")
        bb.autoroute()
        assert len(bb.project.wires) == 1

    def test_connect_with_pin_ref(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (2, 2), "NE555")
        pb.place("R1", (0, 0), (0, 4), "10k")
        pb.connect("R1.2", "U1.TRIG", net="trig")
        pb.autoroute()
        assert len(pb.project.wires) == 1
        assert pb.project.wires[0].net == "trig"

    def test_place_lib(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        assert len(pb.project.components) == 1
        assert pb.project.components[0].comp_def.name == "NE555"
        assert len(pb.project.components[0].comp_def.pins) == 8

    def test_place_lib_unknown_component(self):
        pb = Perfboard(10, 10)
        with pytest.raises(KeyError, match="Unknown component"):
            pb.place_lib("X1", (0, 0), "DoesNotExist")

    def test_connect_unknown_component_ref(self):
        pb = Perfboard(10, 10)
        with pytest.raises(ValueError, match="not found"):
            pb.connect("R99.1", (5, 5), net="x")

    def test_connect_unknown_pin(self):
        pb = Perfboard(20, 20)
        pb.place_lib("U1", (0, 0), "NE555")
        with pytest.raises(ValueError, match="Pin.*not found"):
            pb.connect("U1.NONEXISTENT", (5, 5), net="x")

    def test_autoroute_multiple_nets(self):
        pb = Perfboard(10, 15)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.place("R2", (4, 0), (4, 4), "2k")
        pb.connect((0, 0), (4, 0), net="VCC")
        pb.connect((0, 4), (4, 4), net="sig")
        pb.autoroute()
        assert len(pb.project.wires) == 2
        nets = {w.net for w in pb.project.wires}
        assert nets == {"VCC", "sig"}

    def test_autoroute_clears_pending(self):
        pb = Perfboard(10, 10)
        pb.connect((0, 0), (0, 5), net="A")
        pb.autoroute()
        pb.autoroute()
        assert len(pb.project.wires) == 1

    def test_auto_net_name(self):
        pb = Perfboard(10, 10)
        pb.connect((0, 0), (0, 5))
        pb.connect((9, 0), (9, 5))
        pb.autoroute()
        nets = {w.net for w in pb.project.wires}
        assert len(nets) == 2


# ── Acceptance: CD4017 LED chaser (TODO criterion) ──────────────────


class TestCD4017Chaser:
    """The crossing CD4017 Q-outputs that the old router could not route.

    Acceptance criterion from TODO.md: this circuit must wire fully via
    autoroute() instead of by hand.
    """

    def _build(self):
        pb = Perfboard(22, 28)
        pb.place_lib("U1", (4, 10), "CD4017")
        pb.place("SW1", (0, 16), (0, 18), "CLK")
        pb.place("R_PD", (2, 16), (2, 20), "10k")
        pb.place("RL0", (16, 6), (16, 8), "330")
        pb.place("D0", (18, 8), (18, 9), "red")
        pb.place("RL1", (16, 14), (16, 16), "330")
        pb.place("D1", (18, 16), (18, 17), "red")
        pb.place("RL2", (16, 22), (16, 24), "330")
        pb.place("D2", (18, 24), (18, 25), "red")
        pb.place("J1", (20, 0), (20, 2), "VCC/GND")
        pb.connect("U1.VDD", "SW1.1", (20, 0), net="VCC")
        pb.connect("U1.VSS", "U1.CLK_INH", (2, 20), (18, 9), (18, 17),
                   (18, 25), (20, 2), net="GND")
        pb.connect("SW1.2", (2, 16), "U1.CLK", net="CLK")
        pb.connect("U1.Q3", "U1.RESET", net="autoreset")
        pb.connect("U1.Q0", (16, 6), net="q0")
        pb.connect((16, 8), (18, 8), net="led0")
        pb.connect("U1.Q1", (16, 14), net="q1")
        pb.connect((16, 16), (18, 16), net="led1")
        pb.connect("U1.Q2", (16, 22), net="q2")
        pb.connect((16, 24), (18, 24), net="led2")
        return pb

    def test_routes_fully(self):
        pb = self._build()
        declared = set(pb._pending)
        pb.autoroute()             # must not raise
        wires = pb.project.wires
        assert {w.net for w in wires} == declared    # every net connected

    def test_no_shorts(self):
        pb = self._build()
        pb.autoroute()
        occ = {}
        for w in pb.project.wires:
            for p in w.path:
                occ.setdefault((p, w.layer), set()).add(w.net)
        shorts = {k: v for k, v in occ.items() if len(v) > 1}
        assert not shorts, f"nets shorted: {shorts}"

    def test_uses_jumper_layer(self):
        # The crossings can only be resolved with at least one jumper.
        pb = self._build()
        pb.autoroute()
        assert any(w.layer == "F.Cu" for w in pb.project.wires)


# ── Breadboard-specific routing ─────────────────────────────────────


class TestBreadboardStrip:
    def test_perfboard_strip_is_singleton(self):
        board = _board()
        strip = board.connected_strip(3, 5)
        assert strip == frozenset({(3, 5)})

    def test_breadboard_top_strip(self):
        from kiedit.core.library.boards import make_breadboard
        board = make_breadboard("half")
        strip = board.connected_strip(0, 5)
        assert strip == frozenset({(r, 5) for r in range(5)})

    def test_breadboard_bottom_strip(self):
        from kiedit.core.library.boards import make_breadboard
        board = make_breadboard("half")
        strip = board.connected_strip(7, 5)
        assert strip == frozenset({(r, 5) for r in range(5, 10)})


class TestBreadboardRouting:
    def test_same_strip_no_wire(self):
        """Two pads in the same strip need no wire — already connected."""
        bb = Breadboard("half")
        bb.connect("a5", "c5", net="VCC")
        bb.autoroute()
        assert len(bb.project.wires) == 0

    def test_adjacent_columns_same_half(self):
        """Route between strips two columns apart in the same half."""
        bb = Breadboard("half")
        bb.connect("a5", "a7", net="sig")
        bb.autoroute()
        assert len(bb.project.wires) == 1
        w = bb.project.wires[0]
        assert len(w.path) == 2  # a jumper touches only its two end holes
        assert {c for _, c in w.path} == {4, 6}

    def test_cross_dip_gap(self):
        """Route across the DIP gap (top half to bottom half)."""
        bb = Breadboard("half")
        bb.connect("a5", "f5", net="sig")
        bb.autoroute()
        assert len(bb.project.wires) == 1

    def test_strip_claiming_blocks_other_nets(self):
        """Using a hole in a strip claims the strip for that net."""
        bb = Breadboard("half")
        bb.place("R1", "a1", "a5", "1k")
        bb.place("R2", "f1", "f5", "2k")
        bb.connect("a5", "f5", net="net1")
        bb.connect("a1", "f1", net="net2")
        bb.autoroute()
        assert len(bb.project.wires) == 2
        nets = {w.net for w in bb.project.wires}
        assert nets == {"net1", "net2"}

    def test_multi_source_finds_shorter_path(self):
        """Router should pick the best hole in the strip, not just the pad."""
        bb = Breadboard("half")
        bb.connect("a1", "f3", net="sig")
        bb.autoroute()
        w = bb.project.wires[0]
        path_set = set(w.path)
        # The path should go through a hole in the top strip for col 1
        # and enter column 3 — using e1→e2→e3→f3 is shorter than a1→...→f3
        # Just verify it found a valid short path
        assert len(w.path) <= 6  # worst case without strip: a1→b1→...→f1→f2→f3 = 8

    def test_three_pads_two_in_same_strip(self):
        """Three pads, two in the same strip — should produce only 1 wire."""
        bb = Breadboard("half")
        # a3 and c3 are in the same strip (top, col 3)
        # f5 is in a different strip (bottom, col 5)
        bb.connect("a3", "c3", "f5", net="VCC")
        bb.autoroute()
        assert len(bb.project.wires) == 1

    def test_breadboard_with_ic(self):
        """Route connections on a breadboard with an IC spanning the gap."""
        bb = Breadboard("half")
        bb.place_lib("U1", "e3", "NE555")
        # NE555 pins: left col at e3..h3, right col at e6..h6
        # Connect VCC (pin 8 at e6) to a pad in top half
        bb.connect("U1.VCC", "a10", net="VCC")
        bb.autoroute()
        assert len(bb.project.wires) == 1


class TestTapsAcrossLayers:
    """A jumper that leaves in the middle of a trace is soldered to it."""

    def test_trunk_is_split_at_the_tap(self):
        trunk = Wire(net="n", path=[(0, 0), (0, 1), (0, 2)], layer="B.Cu")
        jumper = Wire(net="n", path=[(0, 1), (1, 1)], layer="F.Cu")
        assert [w.path for w in _solder_taps([trunk, jumper])] == [
            [(0, 0), (0, 1)], [(0, 1), (0, 2)], [(0, 1), (1, 1)]]

    @pytest.mark.parametrize("core", ["python", "c"])
    def test_routed_nets_are_connected(self, core, monkeypatch):
        """Random boards: every routed net is one piece, by the netlist."""
        if core == "python":
            monkeypatch.setenv("KIEDIT_CORE", "python")
        elif native.lib is None:
            pytest.skip("C core not built")
        else:
            monkeypatch.delenv("KIEDIT_CORE", raising=False)
        jumpers = 0
        for seed in range(150):
            rng = random.Random(seed)
            holes = [(r, c) for r in range(12) for c in range(12)]
            rng.shuffle(holes)
            pads = {f"n{i}": [holes.pop() for _ in range(rng.randint(2, 5))] for i in range(5)}
            project = Project(name="t", board=make_generic(12, 12))
            try:
                wires = autoroute(project, pads)
            except ValueError:
                continue
            jumpers += any(w.layer == "F.Cu" for w in wires)
            nets = build_netlist(project)
            for name, holes_ in pads.items():
                assert len({id(nets.net_at(*h)) for h in holes_}) == 1, (seed, name)
        assert jumpers > 20
