"""The C core must agree with the Python code, hole by hole."""

import random

import pytest

import circuits
from bench.route_bench import SCENARIOS
from kiedit.core import native
from kiedit.core.native import Hole
from kiedit.core.netlist import build_netlist
from kiedit.core.placer import PlaceNet, PlacementTrace, optimize_placement, optimize_python
from kiedit.core.router import Router
from kiedit.core.rules import check_python


@pytest.fixture(autouse=True)
def core_is_built(monkeypatch):
    monkeypatch.delenv("KIEDIT_CORE", raising=False)
    assert native.enabled(), "run make -C ccore"


def run_reference(project, connections, **options):
    router = Router(project.board, **options)
    router.seed_obstacles(project)
    try:
        return router.route(connections), router.trace, ""
    except ValueError as exc:
        return None, router.trace, str(exc)


def run_core(project, connections, **options):
    try:
        return *native.route(project, connections, **options), ""
    except ValueError as exc:
        return None, exc.trace, str(exc)


def compare(project, connections, **options):
    want, got = run_reference(project, connections, **options), run_core(project, connections, **options)
    assert got[2] == want[2]
    assert got[0] == want[0]
    assert got[1].events == want[1].events
    return want[2]


@pytest.mark.parametrize("name", SCENARIOS)
def test_bench_scenarios(name):
    assert compare(*SCENARIOS[name]()) == ""


def test_random_perfboards():
    failures = 0
    for seed in range(1500):
        rng = random.Random(seed)
        project = circuits.perfboard(rng, wires=rng.choice((0, 0, 2)))
        options = {"max_iterations": 12, "num_layers": rng.choice((1, 2, 2)),
                   "layer": rng.choice(("B.Cu", "F.Cu")), "pfac_mult": rng.choice((1.4, 2.0)),
                   "history_inc": rng.choice((0.7, 2.0)), "bend_penalty": rng.choice((0.3, 2.0))}
        failures += compare(project, circuits.nets(rng, project), **options) != ""
    assert 50 < failures < 1450         # both outcomes were really exercised


def test_random_breadboards():
    failures = 0
    for seed in range(250):
        rng = random.Random(seed)
        project = circuits.breadboard(rng, wires=rng.choice((0, 0, 3)))
        failures += compare(project, circuits.nets(rng, project)) != ""
    assert failures < 200


def test_random_netlists():
    for seed in range(1500):
        rng = random.Random(seed)
        make = circuits.breadboard if seed % 2 else circuits.perfboard
        project = make(rng, wires=rng.randint(0, 12))
        want = build_netlist(project)
        at, pins, names = native.netlist(project)
        assert at.keys() == want._by_node.keys()
        # The numbering may differ, the partition may not.
        number = {}
        for node, net in want._by_node.items():
            assert number.setdefault(id(net), at[node]) == at[node]
        assert len(set(number.values())) == len(number) == len(want.nets) == len(names)
        for net in want.nets:
            assert names[number[id(net)]] == sorted(net.declared)
        assert {k: number[id(v)] for k, v in want._by_pin.items()} == pins


def place_nets(rng, project):
    pins = [(c, p) for c in project.components for p in c.comp_def.pins]
    out = []
    for i in range(rng.randint(1, 6)):
        chosen = rng.sample(pins, min(len(pins), rng.randint(1, 5)))
        anchors = [(0, 0)] if rng.random() < 0.3 else []
        out.append(PlaceNet(f"n{i}", chosen, anchors))
    return out


def test_random_placements():
    for seed in range(300):
        runs = []
        for optimize in (optimize_python, optimize_placement):
            rng = random.Random(seed)
            project = circuits.perfboard(rng)
            nets = place_nets(rng, project)
            fixed = {c.ref for c in project.components if rng.random() < 0.2}
            trace = PlacementTrace()
            cost = optimize(project, nets, fixed=fixed, seed=seed * 7919 ** 3, epochs=15, trace=trace)
            runs.append((cost, trace.snapshots, [(c.row, c.col, c.rotation) for c in project.components]))
        assert runs[0] == runs[1], seed


def test_random_rule_checks():
    seen = {}
    for seed in range(2000):
        rng = random.Random(seed)
        project = (circuits.breadboard if seed % 2 else circuits.perfboard)(rng, wires=rng.randint(0, 10))
        for i, comp in enumerate(project.components):
            comp.ref = rng.choice(("U", "C", "CON", "R", "c", "Ü")) + str(i)
            comp.comp_def.category = rng.choice(("ic", "mcu", "passive"))
            names = rng.sample(("VCC", "GND", "V-", "vcc", "OUT", "AVCC", "IN", "Ω"), 8)
            for pin in comp.comp_def.pins:
                pin.name = names.pop() if names and rng.random() < 0.5 else pin.name
            comp.no_connect = {p.name for p in comp.comp_def.pins if rng.random() < 0.6}
        options = {"power": rng.random() < 0.7, "decoupling": rng.random() < 0.5}
        want = check_python(project, **options)
        assert native.check(project, **options) == want, seed
        for f in want:
            seen[f.rule] = seen.get(f.rule, 0) + 1
    assert len(seen) == 7 and min(seen.values()) > 50, seen


def test_random_fits():
    seen = [0] * 4
    for seed in range(3000):
        rng = random.Random(seed)
        project = circuits.perfboard(rng)
        comp = circuits.part(rng, "NEW", rng.randrange(project.board.rows), rng.randrange(project.board.cols))
        result, (r, c), other = native.fit(project, comp)
        seen[result] += 1
        try:
            project.add_component(comp)
            assert result == 0
        except ValueError as exc:
            assert f"({r},{c})" in str(exc)
            assert ["", "outside", "fixed zone", f"overlaps with {other} "][result] in str(exc) and result
    assert min(seen) > 50, seen


def test_board_geometry():
    for seed in range(40):
        rng = random.Random(seed)
        project = circuits.breadboard(rng) if seed % 2 else circuits.perfboard(rng)
        board, c = project.board, native.CBoard(project.board)
        x, y = native.C.c_double(), native.C.c_double()
        holes = [(r, k) for r in range(board.rows) for k in range(board.cols)]
        for h in holes:
            native.lib.ki_board_pad_mm(c.ptr, *h, x, y)
            assert (x.value, y.value) == board.pad_mm(*h)
            strip = board.connected_strip(*h)
            for other in rng.sample(holes, 12) + list(strip):
                assert native.lib.ki_board_same_strip(c.ptr, Hole(*h), Hole(*other)) == (other in strip)


def test_bad_input_is_refused():
    project = circuits.perfboard(random.Random(1))
    with pytest.raises(ValueError, match="outside the board"):
        native.route(project, {"n": [(0, 0), (99, 0)]})
    for options in ({"num_layers": 3}, {"max_iterations": 0}, {"via_penalty": -1.0},
                    {"pfac0": float("nan")}):
        with pytest.raises(ValueError, match="invalid routing options"):
            native.route(project, {"n": [(0, 0), (1, 0)]}, **options)
    lib, hole = native.lib, native._holes
    for rows, cols, pitch in ((0, 5, 2.54), (5, 0, 2.54), (2000, 2000, 2.54), (5, 5, 0.0)):
        assert not lib.ki_board_create(rows, cols, pitch)
    p = native.CProject(project)
    for off in (-2 ** 31, 2 ** 31 - 1):
        assert lib.ki_project_add_component(p.ptr, hole([(0, 0), (off, 0)]), 2, 0, 0, 0) == -2
        assert lib.ki_project_add_component(p.ptr, hole([(0, 0)]), 1, off, 0, 0) == -2
    assert lib.ki_project_add_component(p.ptr, hole([(0, 0)]), 1, 0, 0, 4) == -1


def test_exported_library_is_current():
    import json

    import make_library
    assert json.loads(make_library.TARGET.read_text(encoding="utf-8")) == make_library.library()
