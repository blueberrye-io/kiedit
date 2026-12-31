"""Write the circuits and results that the Swift tests check against.

    PYTHONPATH=.:ccore/python:ccore/tests python ccore/tests/make_golden.py
"""

import json
import random
from pathlib import Path

import circuits
from bench.route_bench import SCENARIOS
from kiedit.core.library.boards.loader import load_builtin_board
from kiedit.core.netlist import build_netlist
from kiedit.core.model import Project
from kiedit.core.placer import optimize_python
from kiedit.core.rules import check_python
from kiedit.persistence.project_io import _project_from_dict, _project_to_dict
from kiedit.ui.notebook import Breadboard, Perfboard
from test_core import place_nets, run_reference

LAYERS = ("B.Cu", "F.Cu")


def wire(w):
    return {"net": w.net, "layer": LAYERS.index(w.layer), "path": [list(h) for h in w.path]}


def describe(project):
    b = project.board
    return {
        "rows": b.rows, "cols": b.cols, "pitch": b.pitch_mm,
        "breadboard": b.has_strips, "rails": bool(b.bus_rows),
        "fixedZones": [[z.row_start, z.col_start, z.rows, z.cols] for z in b.zones],
        "components": [{"pins": [[p.row_offset, p.col_offset] for p in c.comp_def.pins],
                        "row": c.row, "col": c.col, "turns": c.rotation.value // 90}
                       for c in project.components],
        "wires": [wire(w) for w in project.wires],
    }


def routing(name, project, connections):
    wires, _, error = run_reference(project, connections)
    return {"name": name, "project": describe(project),
            "nets": [{"name": n, "pads": [list(h) for h in p]} for n, p in connections.items()],
            "routed": [wire(w) for w in wires or []], "error": error}


def netlist(seed):
    rng = random.Random(seed)
    project = (circuits.breadboard if seed % 2 else circuits.perfboard)(rng, wires=8)
    nets = build_netlist(project).nets
    return {"name": f"netlist {seed}", "project": describe(project), "count": len(nets),
            "shorts": sorted(sorted(n.declared) for n in nets if n.is_short)}


def placement(seed):
    rng = random.Random(seed)
    project = circuits.perfboard(rng)
    nets = place_nets(rng, project)
    index = {id(c): i for i, c in enumerate(project.components)}
    out = {"name": f"placement {seed}", "seed": seed, "epochs": 20, "project": describe(project),
           "nets": [{"name": n.name, "pads": [list(a) for a in n.anchors],
                     "pins": [[index[id(c)], c.comp_def.pins.index(p)] for c, p in n.pins]} for n in nets]}
    out["cost"] = optimize_python(project, nets, seed=seed, epochs=20)
    out["positions"] = [[c.row, c.col, c.rotation.value // 90] for c in project.components]
    return out


def random_routing(seed):
    rng = random.Random(seed)
    project = (circuits.breadboard if seed % 2 else circuits.perfboard)(rng, wires=seed % 3)
    return routing(f"random {seed}", project, circuits.nets(rng, project))


def file(project, **options):
    """A .kiedit file with the rule check of the reloaded project."""
    data = json.loads(json.dumps(_project_to_dict(project)))
    findings = check_python(_project_from_dict(data), decoupling=True)
    return {"file": data, "findings": [
        [f.severity.value, f.rule, f.component or "", f.pin or "", f"{f.pad}", f.message, *f.nets]
        for f in findings]}


def files():
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "LM324", flip=True)
    bb.place("R1", "a3", "a7", "10k")
    bb.wire("b+15", "j15")
    yield file(bb.project)
    pb = Perfboard(20, 24)
    pb.place_lib("U1", (3, 6), "CD4017")
    pb.place("R1", (15, 2), (15, 6), "1k")
    pb.place("D1", (17, 9), (18, 9), "rot, 3 mm")
    pb.project.components[0].no_connect.discard("Q3")
    yield file(pb.project)
    pb.connect("U1.Q0", (15, 2), net="Ausgang/ä")
    pb.connect((15, 6), (17, 9), net="led")
    pb.autoroute()
    yield file(pb.project)
    yield file(Project("dev", load_builtin_board("atmega328p_dev")))


golden = {
    "files": list(files()),
    "routing": [routing(n, *make()) for n, make in SCENARIOS.items()] + [random_routing(s) for s in range(30)],
    "netlist": [netlist(s) for s in range(20)],
    "placement": [placement(s) for s in range(12) if s != 0],
}
target = Path(__file__).resolve().parent.parent / "SwiftTests/golden.json"
target.write_text(json.dumps(golden, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print(target, target.stat().st_size, "bytes")
