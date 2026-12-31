"""Long comparison of the C core with the Python code on fresh random circuits, in parallel.

    PYTHONPATH=.:ccore/tests python ccore/tests/soak.py [FACTOR] [WORKERS]

FACTOR 1 repeats the amounts of test_core.py with other seeds; 100 takes a few minutes on a fast machine.
Build the core with sanitizers for this run to catch memory errors as well, see ccore/README.md.
"""
import multiprocessing
import random
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

BASE = {"perfboard": 1500, "breadboard": 250, "netlist": 1500, "placement": 300, "rules": 2000, "fit": 3000}
FIRST = 100_000            # the unit tests use the seeds below this


def one(kind, seed):
    import circuits
    import test_core as t
    from kiedit.core import native
    from kiedit.core.netlist import build_netlist
    from kiedit.core.placer import PlacementTrace, optimize_placement, optimize_python
    from kiedit.core.rules import check_python
    rng = random.Random(seed)
    if kind == "perfboard":
        project = circuits.perfboard(rng, wires=rng.choice((0, 0, 2)))
        options = {"max_iterations": 12, "num_layers": rng.choice((1, 2, 2)), "layer": rng.choice(("B.Cu", "F.Cu")),
                   "pfac_mult": rng.choice((1.4, 2.0)), "history_inc": rng.choice((0.7, 2.0)),
                   "bend_penalty": rng.choice((0.3, 2.0))}
        t.compare(project, circuits.nets(rng, project), **options)
    elif kind == "breadboard":
        project = circuits.breadboard(rng, wires=rng.choice((0, 0, 3)))
        t.compare(project, circuits.nets(rng, project))
    elif kind == "netlist":
        project = (circuits.breadboard if seed % 2 else circuits.perfboard)(rng, wires=rng.randint(0, 12))
        want = build_netlist(project)
        at, pins, names = native.netlist(project)
        assert at.keys() == want._by_node.keys()
        number = {}
        for node, net in want._by_node.items():
            assert number.setdefault(id(net), at[node]) == at[node]
        assert len(set(number.values())) == len(number) == len(want.nets) == len(names)
        for net in want.nets:
            assert names[number[id(net)]] == sorted(net.declared)
        assert {k: number[id(v)] for k, v in want._by_pin.items()} == pins
    elif kind == "placement":
        runs = []
        for optimize in (optimize_python, optimize_placement):
            rng = random.Random(seed)
            project = circuits.perfboard(rng)
            nets = t.place_nets(rng, project)
            fixed = {c.ref for c in project.components if rng.random() < 0.2}
            trace = PlacementTrace()
            cost = optimize(project, nets, fixed=fixed, seed=seed * 7919 ** 3, epochs=15, trace=trace)
            runs.append((cost, trace.snapshots, [(c.row, c.col, c.rotation) for c in project.components]))
        assert runs[0] == runs[1]
    elif kind == "rules":
        project = (circuits.breadboard if seed % 2 else circuits.perfboard)(rng, wires=rng.randint(0, 10))
        for i, comp in enumerate(project.components):
            comp.ref = rng.choice(("U", "C", "CON", "R", "c", "Ü")) + str(i)
            comp.comp_def.category = rng.choice(("ic", "mcu", "passive"))
            names = rng.sample(("VCC", "GND", "V-", "vcc", "OUT", "AVCC", "IN", "Ω"), 8)
            for pin in comp.comp_def.pins:
                pin.name = names.pop() if names and rng.random() < 0.5 else pin.name
            comp.no_connect = {p.name for p in comp.comp_def.pins if rng.random() < 0.6}
        options = {"power": rng.random() < 0.7, "decoupling": rng.random() < 0.5}
        assert native.check(project, **options) == check_python(project, **options)
    elif kind == "fit":
        project = circuits.perfboard(rng)
        comp = circuits.part(rng, "NEW", rng.randrange(project.board.rows), rng.randrange(project.board.cols))
        result, (r, c), other = native.fit(project, comp)
        try:
            project.add_component(comp)
            assert result == 0
        except ValueError as exc:
            assert f"({r},{c})" in str(exc)
            assert ["", "outside", "fixed zone", f"overlaps with {other} "][result] in str(exc) and result


def batch(kind, start, count):
    from kiedit.core import native
    assert native.enabled(), "run make -C ccore"
    bad = []
    for seed in range(start, start + count):
        try:
            one(kind, seed)
        except Exception as exc:                      # a difference, or an error on one side only
            bad.append((kind, seed, repr(exc)[:160]))
    return kind, count, bad


def main(argv):
    factor = int(argv[0]) if argv else 1
    workers = int(argv[1]) if len(argv) > 1 else None
    jobs, size = [], 100
    for kind, n in BASE.items():
        jobs += [(kind, FIRST + i, min(size, n * factor - i)) for i in range(0, n * factor, size)]
    done, bad = dict.fromkeys(BASE, 0), []
    # fork keeps a sanitizer runtime that was preloaded into this process
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as pool:
        for k, future in enumerate(as_completed([pool.submit(batch, *j) for j in jobs]), 1):
            kind, count, found = future.result()
            done[kind] += count
            bad += found
            if k % max(1, len(jobs) // 10) == 0:
                print(f"{k}/{len(jobs)} batches, {len(bad)} differences", flush=True)
    print("circuits compared:", done, "total", sum(done.values()))
    for b in bad[:20]:
        print("DIFFERENCE", *b)
    print("differences:", len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
