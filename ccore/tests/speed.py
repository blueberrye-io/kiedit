"""Python prototype against C core: time per circuit."""

import random
import time

import circuits
from bench.route_bench import SCENARIOS
from kiedit.core import native
from kiedit.core.router import Router


def best(run, times):
    out = []
    for _ in range(times):
        t = time.perf_counter()
        run()
        out.append(time.perf_counter() - t)
    return min(out) * 1000


def prototype(project, connections):
    router = Router(project.board)
    router.seed_obstacles(project)
    try:
        router.route(connections)
    except ValueError:
        pass


def core(project, connections):
    try:
        native.route(project, connections)
    except ValueError:
        pass


cases = {name: SCENARIOS[name]() for name in ("power", "cd4017", "shiftchain")}
for seed in (0, 22):
    rng = random.Random(seed)
    project = circuits.breadboard(rng)
    cases[f"breadboard {seed}"] = project, circuits.nets(rng, project)
print(f"{'circuit':<14}{'Python ms':>11}{'C ms':>9}{'factor':>8}")
for name, case in cases.items():
    p, c = best(lambda: prototype(*case), 3), best(lambda: core(*case), 10)
    print(f"{name:<14}{p:>11.1f}{c:>9.2f}{p / c:>8.0f}")
