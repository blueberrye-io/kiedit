"""Placement optimizer — simulated annealing on the perfboard grid.

Given a *logical* netlist (which pins should connect — from ``pb.net()`` labels
or extracted from existing wiring) the optimizer repositions the movable
components to minimise total wirelength *before* routing.

Cost is **HPWL** (half-perimeter wirelength): per net the half-perimeter of the
bounding box over its pin holes, summed.  It is cheap and correlates well with
routed length, so it is the standard placement proxy.

Simulated annealing fits the perfboard: a discrete grid, 90° rotations, hard
no-overlap, fixed components — all handled by proposing legal moves (shift /
rotate / jump) and accepting worse ones with probability ``exp(-ΔC/T)`` as the
temperature ``T`` cools.  Like the router it is *observable*: a
:class:`PlacementTrace` records a board snapshot per epoch, so the settling can
be replayed as a video (see ``kiedit/core/timeline.py``).

Pure logic, no UI / render deps (portable to the Swift core).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace

from kiedit.core.model.component import Component, Pin, Rotation
from kiedit.core.model.project import Project

_ROTATIONS = (Rotation.R0, Rotation.R90, Rotation.R180, Rotation.R270)


# ── Logical net for the placer ──────────────────────────────────────


@dataclass
class PlaceNet:
    """One logical net as the placer sees it: movable pins + fixed anchors."""

    name: str
    pins: list[tuple[Component, Pin]] = field(default_factory=list)
    anchors: list[tuple[int, int]] = field(default_factory=list)   # fixed holes


# ── Observable trace (for the placement video) ──────────────────────


@dataclass
class PlacementSnapshot:
    """A whole-board state during annealing."""

    positions: dict[str, tuple[int, int, Rotation]]   # ref -> (row, col, rot)
    caption: str
    cost: float


@dataclass
class PlacementTrace:
    """Ordered board snapshots over the annealing run (first → settled)."""

    snapshots: list[PlacementSnapshot] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.snapshots)


# ── Geometry helpers ─────────────────────────────────────────────────


def _footprint(comp: Component, row: int, col: int, rot: Rotation):
    """All holes the component's *body* covers at a hypothetical placement.

    Thin alias for :meth:`Component.body_holes` — the optimizer and
    ``Project.add_component`` must agree on what a part occupies, so the
    geometry lives in the model and both sides ask it.
    """
    return comp.body_holes(row, col, rot)


def _net_hpwl(net: PlaceNet) -> float:
    rs: list[int] = []
    cs: list[int] = []
    for comp, pin in net.pins:
        dr, dc = pin.rotated(comp.rotation)
        rs.append(comp.row + dr)
        cs.append(comp.col + dc)
    for (r, c) in net.anchors:
        rs.append(r)
        cs.append(c)
    if len(rs) < 2:
        return 0.0
    return (max(rs) - min(rs)) + (max(cs) - min(cs))


def hpwl(nets: list[PlaceNet]) -> float:
    """Total half-perimeter wirelength over *nets* at current positions."""
    return sum(_net_hpwl(n) for n in nets)


# ── Optimizer ────────────────────────────────────────────────────────


def optimize_placement(
    project: Project,
    nets: list[PlaceNet],
    *,
    fixed: set[str] | None = None,
    seed: int = 0,
    epochs: int = 80,
    moves_per_epoch: int | None = None,
    trace: PlacementTrace | None = None,
) -> float:
    """Anneal the movable components to minimise HPWL; returns final cost.

    Mutates ``component.row/col/rotation`` in place.  Components in *fixed*,
    in a board fixed-zone, or touching no net are never moved.  Moves that
    leave the board, enter a fixed zone, or overlap another component are
    rejected, so the placement stays legal throughout.
    """
    from kiedit.core import native
    if native.enabled():
        try:
            return _optimize_native(native, project, nets, fixed=set(fixed or ()), seed=seed,
                                    epochs=epochs, moves_per_epoch=moves_per_epoch, trace=trace)
        except native.Unsupported:
            pass
    return optimize_python(project, nets, fixed=fixed, seed=seed, epochs=epochs,
                           moves_per_epoch=moves_per_epoch, trace=trace)


def _optimize_native(native, project, nets, *, epochs, trace, **options) -> float:
    steps: list[tuple[int, float, dict]] = []
    cost = native.optimize_placement(
        project, nets, epochs=epochs, **options,
        on_epoch=None if trace is None else lambda *step: steps.append(step))
    for epoch, now, positions in steps:
        caption = ("Platzierung" if len(steps) == 1 else
                   "Start" if epoch < 0 else
                   f"Platziert (HPWL {now:.0f})" if epoch == epochs else
                   f"Optimieren … (HPWL {now:.0f})")
        trace.snapshots.append(PlacementSnapshot(positions, caption, now))
    return cost


def optimize_python(
    project: Project,
    nets: list[PlaceNet],
    *,
    fixed: set[str] | None = None,
    seed: int = 0,
    epochs: int = 80,
    moves_per_epoch: int | None = None,
    trace: PlacementTrace | None = None,
) -> float:
    """The annealing in Python; :func:`optimize_placement` prefers the C core."""
    board = project.board
    fixed = set(fixed or ())
    rng = random.Random(seed)

    # Components touched by ≥1 net and not pinned are the movable set.
    in_net: set[str] = {c.ref for n in nets for (c, _p) in n.pins}
    movable = [c for c in project.components
               if c.ref in in_net and c.ref not in fixed]
    comp_nets: dict[str, list[int]] = {c.ref: [] for c in project.components}
    for i, net in enumerate(nets):
        for comp, _pin in net.pins:
            if i not in comp_nets[comp.ref]:     # two pins on one net
                comp_nets[comp.ref].append(i)

    occupancy: dict[tuple[int, int], str] = {}
    for comp in project.components:
        for h in _footprint(comp, comp.row, comp.col, comp.rotation):
            occupancy[h] = comp.ref

    def legal(comp: Component, row: int, col: int, rot: Rotation) -> bool:
        seen: set[tuple[int, int]] = set()
        for (r, c) in _footprint(comp, row, col, rot):
            if (r, c) in seen or not board.in_bounds(r, c) \
                    or not board.is_free(r, c):
                return False
            owner = occupancy.get((r, c))
            if owner is not None and owner != comp.ref:
                return False
            seen.add((r, c))
        return True

    def place(comp: Component, row: int, col: int, rot: Rotation) -> None:
        for h in _footprint(comp, comp.row, comp.col, comp.rotation):
            occupancy.pop(h, None)
        comp.row, comp.col, comp.rotation = row, col, rot
        for h in _footprint(comp, row, col, rot):
            occupancy[h] = comp.ref

    net_cost = [_net_hpwl(n) for n in nets]

    def snapshot(caption: str) -> None:
        if trace is None:
            return
        trace.snapshots.append(PlacementSnapshot(
            positions={c.ref: (c.row, c.col, c.rotation)
                       for c in project.components},
            caption=caption, cost=sum(net_cost),
        ))

    if not movable or not any(net_cost):
        snapshot("Platzierung")
        return sum(net_cost)

    moves_per_epoch = moves_per_epoch or max(30, 12 * len(movable))
    t0 = max(1.0, sum(net_cost) / max(1, len(nets)))
    t_end = 0.05
    cooling = (t_end / t0) ** (1.0 / max(1, epochs))

    snapshot("Start")
    temp = t0
    for epoch in range(epochs):
        for _ in range(moves_per_epoch):
            comp = rng.choice(movable)
            row, col, rot = comp.row, comp.col, comp.rotation
            kind = rng.random()
            if kind < 0.6:                                   # local shift
                nr = row + rng.randint(-3, 3)
                nc = col + rng.randint(-3, 3)
                nrot = rot
            elif kind < 0.8:                                 # rotate
                nr, nc = row, col
                nrot = rng.choice([r for r in _ROTATIONS if r != rot])
            else:                                            # global jump
                nr = rng.randrange(board.rows)
                nc = rng.randrange(board.cols)
                nrot = rng.choice(_ROTATIONS)
            if (nr, nc, nrot) == (row, col, rot) \
                    or not legal(comp, nr, nc, nrot):
                continue

            affected = comp_nets[comp.ref]
            old = sum(net_cost[i] for i in affected)
            place(comp, nr, nc, nrot)
            new_each = {i: _net_hpwl(nets[i]) for i in affected}
            delta = sum(new_each.values()) - old
            if delta <= 0 or rng.random() < math.exp(-delta / temp):
                for i, v in new_each.items():                # accept
                    net_cost[i] = v
            else:
                place(comp, row, col, rot)                   # revert
        snapshot(f"Optimieren … (HPWL {sum(net_cost):.0f})")
        temp *= cooling

    snapshot(f"Platziert (HPWL {sum(net_cost):.0f})")
    return sum(net_cost)


def snapshot_components(project: Project,
                        snap: PlacementSnapshot) -> list[Component]:
    """Rebuild the component list at a snapshot's positions (for rendering)."""
    out = []
    for comp in project.components:
        r, c, rot = snap.positions[comp.ref]
        out.append(replace(comp, row=r, col=c, rotation=rot))
    return out
