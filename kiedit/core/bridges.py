"""Jumper-wire router for breadboards.

On a breadboard the substrate already connects whole strips (a–e, f–j, the
power rails).  What is left to do is tie strips together with *bridges*:
wires that fly over the board and touch only their two end holes.  Crossing
another wire is legal, merely ugly.

That makes the problem different from tracing copper:

* A strip belongs to exactly one net, so nets never compete for holes.
  Whether a net can be wired depends on that net alone, not on the order in
  which nets are routed.
* What nets do share is the view from above.  The cost of a bridge is its
  length plus penalties for crossing wires, hiding legs and wire ends, and
  running over parts.

Each net becomes a cheapest spanning tree over its strips (Prim).  The nets
are then torn up and re-laid one at a time while that lowers the total cost.
Every term between two wires is symmetric, so the total falls with each
accepted change and the loop must end.

Pure logic, standard library only — portable to the Swift core.
"""

from __future__ import annotations

from dataclasses import dataclass

from kiedit.core.model.board import Board
from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire

Hole = tuple[int, int]
_EPS = 1e-9


@dataclass(frozen=True)
class BridgeCosts:
    """Weights in units of one hole pitch."""

    diagonal: float = 1.5     # not along a row or a column
    crossing: float = 3.0     # crosses another wire
    covers: float = 3.0       # passes over a leg or a wire end
    over_part: float = 2.0    # runs across a two-pin part
    over_ic: float = 15.0     # runs across a package with 3+ pins
    under_part: float = 30.0  # end hole lies beneath a part's body
    off_rail: float = 6.0     # ties two strips although the net has a rail


class BridgeRouter:
    """Ties the strips of each net together with straight bridges."""

    def __init__(self, board: Board, *, layer: str = "B.Cu",
                 costs: BridgeCosts = BridgeCosts(), max_passes: int = 8):
        self.board = board
        self.layer = layer
        self.costs = costs
        self.max_passes = max_passes
        self._pins: set[Hole] = set()
        self._fixed: list[tuple[Hole, Hole]] = []    # segments already there
        self._taken: set[Hole] = set()               # legs and fixed wire ends
        self._covered: set[Hole] = set()             # beneath a body, no leg
        self._parts: list[tuple[Hole, Hole]] = []    # two-pin bodies
        self._ics: list[tuple[float, float, float, float]] = []
        self._links: list[list[Hole]] = []           # existing wires as joins

    # ── Setup ────────────────────────────────────────────────────────

    def seed(self, project: Project) -> None:
        """Take over the parts and wires that are already on the board."""
        for comp in project.components:
            holes = [(r, c) for _, r, c in comp.pin_positions()]
            self._pins.update(holes)
            self._covered.update(comp.body_holes())
            if len(holes) == 2:
                self._parts.append((holes[0], holes[1]))
            elif holes:
                pts = [self._xy(h) for h in holes]
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                self._ics.append((min(xs), min(ys), max(xs), max(ys)))
        self._covered -= self._pins
        self._taken |= self._pins
        for wire in project.wires:
            path = [tuple(p) for p in wire.path]
            if len(path) < 2:
                continue
            self._links.append(path)
            self._fixed.extend(zip(path, path[1:]))
            self._taken.update({path[0], path[-1]})

    # ── Routing ──────────────────────────────────────────────────────

    def route(self, connections: dict[str, list[Hole]]) -> dict[str, list[Wire]]:
        """Bridge every net; raise ``ValueError`` if one runs out of holes."""
        clusters = {net: self._clusters(pads)
                    for net, pads in connections.items()}
        laid: dict[str, list[tuple[Hole, Hole]]] = {}
        cost: dict[str, float] = {}
        order = sorted(connections, key=lambda n: (len(clusters[n]), n))
        for net in order:
            laid[net] = self._tree(net, clusters[net], self._others(laid, net))
        for _ in range(self.max_passes):
            changed = False
            for net in order:
                others = self._others(laid, net)
                cost[net] = self._total(net, laid[net], clusters[net], others)
                fresh = self._tree(net, clusters[net], others)
                if self._total(net, fresh, clusters[net], others) < cost[net] - _EPS:
                    laid[net] = fresh
                    changed = True
            if not changed:
                break
        return {net: [Wire(net=net, path=[a, b], layer=self.layer)
                      for a, b in laid[net]] for net in connections}

    @staticmethod
    def _others(laid, net) -> list[tuple[Hole, Hole]]:
        return [seg for n, segs in laid.items() if n != net for seg in segs]

    def _clusters(self, pads: list[Hole]) -> list[frozenset[Hole]]:
        """The net's strips, merged where existing wires already join them."""
        find = _UnionFind()
        for path in self._links:
            first = self.board.connected_strip(*path[0])
            for hole in path[1:]:
                find.union(first, self.board.connected_strip(*hole))
        roots: dict[frozenset, None] = {}
        for pad in sorted(set(pads)):
            roots.setdefault(find.root(self.board.connected_strip(*pad)))
        out = []
        for root in roots:
            holes = set(root)
            for strip in list(find.parent):
                if find.root(strip) == root:
                    holes |= strip
            out.append(frozenset(holes))
        return out

    def _tree(self, net: str, clusters: list[frozenset[Hole]],
              others: list[tuple[Hole, Hole]]) -> list[tuple[Hole, Hole]]:
        """Cheapest spanning tree that never strands a strip.

        A strip has only a few free holes, and each bridge uses one.  A new
        strip is therefore only attached if the tree keeps a free hole while
        strips are still waiting.  With at least one free hole per strip and
        2·(n−1) in total this always succeeds.
        """
        if len(clusters) < 2:
            return []
        free = [set(cl) - self._taken for cl in clusters]
        need = 2 * (len(clusters) - 1)
        if any(not f for f in free) or sum(map(len, free)) < need:
            raise ValueError(
                f"Net '{net}': no free hole left for a jumper wire — "
                f"move a part to free up a hole in its strip"
            )
        has_rail = [self._is_rail(cl) for cl in clusters]
        start = max(range(len(clusters)), key=lambda i: (len(free[i]), -i))
        tree, waiting = {start}, set(range(len(clusters))) - {start}
        segs: list[tuple[Hole, Hole]] = []
        while waiting:
            slots = sum(len(free[i]) for i in tree)
            best = None
            for j in sorted(waiting):
                if len(waiting) > 1 and slots + len(free[j]) - 2 < 1:
                    continue
                for i in sorted(tree):
                    extra = (self.costs.off_rail if any(has_rail)
                             and not (has_rail[i] or has_rail[j]) else 0.0)
                    for a in sorted(free[i]):
                        for b in sorted(free[j]):
                            low = self._length(a, b) + extra
                            if best is not None and low > best[0] + _EPS:
                                continue
                            key = (round(self._cost(a, b, others + segs) + extra, 6),
                                   abs(a[1] - b[1]), min(a, b), max(a, b), i, j)
                            if best is None or key < best:
                                best = key
            assert best is not None    # guaranteed by the hole count above
            _, _, lo, hi, i, j = best
            a, b = (lo, hi) if lo in free[i] else (hi, lo)
            free[i].discard(a)
            free[j].discard(b)
            # A rail is where the wire ends, not where it starts.
            segs.append((b, a) if a[0] in self.board.bus_rows else (a, b))
            tree.add(j)
            waiting.discard(j)
        return segs

    # ── Cost ─────────────────────────────────────────────────────────

    def _is_rail(self, cluster) -> bool:
        return any(r in self.board.bus_rows for r, _ in cluster)

    def _xy(self, hole: Hole) -> tuple[float, float]:
        x, y = self.board.pad_mm(*hole)
        return x / self.board.pitch_mm, y / self.board.pitch_mm

    def _length(self, a: Hole, b: Hole) -> float:
        (x0, y0), (x1, y1) = self._xy(a), self._xy(b)
        return ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5

    def _total(self, net, segs, clusters, others) -> float:
        """Cost of a net as laid, each pair of its own wires counted once."""
        total = 0.0
        rail = any(self._is_rail(cl) for cl in clusters)
        rail_holes = {h for cl in clusters if self._is_rail(cl) for h in cl}
        for k, (a, b) in enumerate(segs):
            total += self._cost(a, b, others + segs[:k])
            if rail and a not in rail_holes and b not in rail_holes:
                total += self.costs.off_rail
        return total

    def _cost(self, a: Hole, b: Hole, wires) -> float:
        k = self.costs
        p, q = self._xy(a), self._xy(b)
        cost = self._length(a, b)
        if a[0] != b[0] and a[1] != b[1]:
            cost += k.diagonal
        cost += k.under_part * ((a in self._covered) + (b in self._covered))
        cost += k.covers * sum(_on(self._xy(h), p, q)
                               for h in self._pins if h not in (a, b))
        for c, d in self._fixed + wires:
            r, s = self._xy(c), self._xy(d)
            cost += k.crossing * _cross(p, q, r, s)
            cost += k.covers * (_on(r, p, q) + _on(s, p, q)
                                + _on(p, r, s) + _on(q, r, s))
        for c, d in self._parts:
            cost += k.over_part * _cross(p, q, self._xy(c), self._xy(d))
        for box in self._ics:
            cost += k.over_ic * _over_box(p, q, box)
        return cost


class _UnionFind:
    def __init__(self):
        self.parent: dict = {}

    def root(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            x = self.parent[x]
        return x

    def union(self, a, b) -> None:
        self.parent[self.root(a)] = self.root(b)


# ── Geometry ─────────────────────────────────────────────────────────


def _side(p, q, r) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _cross(p, q, r, s) -> bool:
    """True if two segments cross in their interiors."""
    return (_side(p, q, r) * _side(p, q, s) < -_EPS
            and _side(r, s, p) * _side(r, s, q) < -_EPS)


def _on(h, p, q, reach: float = 0.3) -> bool:
    """True if hole *h* lies beneath the segment, its ends excepted."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    length2 = dx * dx + dy * dy
    if length2 < _EPS:
        return False
    t = ((h[0] - p[0]) * dx + (h[1] - p[1]) * dy) / length2
    if not _EPS < t < 1 - _EPS:
        return False
    return _side(p, q, h) ** 2 / length2 < reach * reach


def _over_box(p, q, box) -> bool:
    """True if the segment passes through the inside of a package outline."""
    x0, y0, x1, y1 = box
    if x1 - x0 < _EPS or y1 - y0 < _EPS:      # pins in one row (TO-92)
        return _cross(p, q, (x0, y0), (x1, y1))
    t0, t1 = 0.0, 1.0
    for start, delta, lo, hi in ((p[0], q[0] - p[0], x0, x1),
                                 (p[1], q[1] - p[1], y0, y1)):
        if abs(delta) < _EPS:
            if not lo + _EPS < start < hi - _EPS:
                return False
            continue
        ta, tb = (lo - start) / delta, (hi - start) / delta
        t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
    return t1 - t0 > _EPS
