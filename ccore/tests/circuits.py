"""Random circuits for comparing the two implementations."""

import random

from kiedit.core.library.boards.breadboard import make_breadboard
from kiedit.core.library.boards.generic import make_generic
from kiedit.core.model import Component, ComponentDef, Pin, Project, Wire, Zone, ZoneType
from kiedit.core.model.component import Rotation


def part(rng, ref, row, col):
    kind = rng.randrange(4)
    if kind == 0:
        pins = [(0, 0), (0, rng.randint(1, 5))]
    elif kind == 1:
        pins = [(0, 0), (rng.randint(1, 3), rng.randint(1, 3))]
    elif kind == 2:
        pins = [(0, 0), (0, 1), (0, 2)]
    else:
        n = rng.randint(2, 7)
        pins = [(0, i) for i in range(n)] + [(-3, i) for i in reversed(range(n))]
    return Component(ref, ComponentDef(ref, pins=[Pin(str(i + 1), r, c) for i, (r, c) in enumerate(pins)]),
                     row, col, rng.choice(list(Rotation)))


def populate(rng, project, tries, wires):
    board, used = project.board, set()
    for i in range(tries):
        comp = part(rng, f"X{i}", rng.randrange(board.rows), rng.randrange(board.cols))
        body = set(comp.body_holes())
        if body & used or not all(board.in_bounds(*h) and board.is_free(*h) for h in body):
            continue
        used |= body
        project.components.append(comp)
    for i in range(wires):
        r, c = rng.randrange(board.rows), rng.randrange(board.cols)
        path = [(r, c)]
        for _ in range(rng.randrange(6)):
            r, c = r + rng.choice((-1, 0, 1)), c + rng.choice((-1, 0, 1))
            if board.in_bounds(r, c):
                path.append((r, c))
        project.wires.append(Wire(f"w{rng.randrange(4)}", path, rng.choice(("B.Cu", "F.Cu"))))
    return project


def perfboard(rng, wires=0):
    board = make_generic(rng.randint(4, 18), rng.randint(4, 18), rng.choice((2.54, 1.27)))
    if rng.random() < 0.3:
        board.zones.append(Zone(ZoneType.FIXED, 0, 0, 2, 3))
    return populate(rng, Project("p", board), rng.randint(0, 9), wires)


def breadboard(rng, wires=0):
    board = make_breadboard(rng.choice(("half", "mini")), rails=rng.random() < 0.6)
    return populate(rng, Project("b", board), rng.randint(1, 9), wires)


def nets(rng, project, most=7):
    """Pins and free holes, dealt out to nets."""
    board = project.board
    holes = [(r, c) for x in project.components for _, r, c in x.pin_positions()]
    holes += [(rng.randrange(board.rows), rng.randrange(board.cols)) for _ in range(6)]
    holes = list(dict.fromkeys(holes))
    rng.shuffle(holes)
    out = {}
    for i in range(rng.randint(1, most)):
        size = rng.randint(1, 5)
        if holes[:size]:
            out[f"{rng.choice('aBzÄ_')}{i}"] = holes[:size]
        holes = holes[size:]
    if len(out) > 1 and rng.random() < 0.3:      # the same node in two nets
        first, second = list(out)[:2]
        out[second].append(out[first][0])
    return out
