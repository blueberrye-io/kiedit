"""Grid-based autorouter for perfboard and breadboard wiring.

Perfboard: each hole is independent — route hole to hole.
Breadboard: holes in the same strip (a-e or f-j per column) are
electrically connected — route strip to strip with multi-source A*.

Uses A* pathfinding with Manhattan distance heuristic.
Multi-point nets are decomposed via minimum spanning tree.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from itertools import count

from kiedit.core.model.board import Board
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.route_trace import EventKind, RouteTrace


# ── Helpers ─────────────────────────────────────────────────────────


def _neighbors(pos: tuple[int, int], board: Board):
    r, c = pos
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc
        if board.in_bounds(nr, nc):
            yield (nr, nc)


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _min_dist_sets(a: set[tuple[int, int]], b: set[tuple[int, int]]) -> int:
    """Minimum Manhattan distance between any pair from two sets."""
    return min(_manhattan(p, q) for p in a for q in b)


# ── A* pathfinding ──────────────────────────────────────────────────


def find_path(
    board: Board,
    start: tuple[int, int] | set[tuple[int, int]] | frozenset[tuple[int, int]],
    end: tuple[int, int] | set[tuple[int, int]] | frozenset[tuple[int, int]],
    obstacles: set[tuple[int, int]],
    *,
    bend_penalty: float = 0,
    cell_cost: dict[tuple[int, int], float] | None = None,
) -> list[tuple[int, int]] | None:
    """A* shortest path on the grid (Manhattan moves only).

    *start* / *end* can be single positions or sets of positions
    (multi-source / multi-target).  Returns the path including the
    chosen start and end positions, or None if no path exists.

    *bend_penalty* adds extra cost on each change of direction, so among
    equal-length routes the straightest is preferred (fewer corners ⇒
    less blocked area for later nets).

    *cell_cost* is an optional per-cell surcharge added when entering a
    cell — the hook used by negotiated-congestion routing (stage 3) to
    make crowded cells expensive without hard-blocking them.
    """
    # Single positions are always valid (caller's explicit choice).
    # Sets are filtered — some candidates may be blocked, others available.
    if isinstance(start, tuple):
        valid_starts: set[tuple[int, int]] = {start}
    else:
        valid_starts = set(start) - obstacles

    if isinstance(end, tuple):
        valid_ends: set[tuple[int, int]] = {end}
    else:
        valid_ends = set(end) - obstacles

    if not valid_starts or not valid_ends:
        return None

    # Already connected?
    overlap = valid_starts & valid_ends
    if overlap:
        return [next(iter(overlap))]

    surcharge = cell_cost or {}
    seq = count()  # tie-breaker so heap never compares cells/directions

    # A* state is (cell, incoming_direction): the bend penalty makes the
    # cost of a move depend on the direction we arrived from.
    Dir = tuple[int, int] | None
    open_set: list[tuple[float, float, int, tuple[int, int], Dir]] = []
    came_from: dict[tuple[tuple[int, int], Dir], tuple[tuple[int, int], Dir]] = {}
    g_score: dict[tuple[tuple[int, int], Dir], float] = {}

    for s in valid_starts:
        h = min(_manhattan(s, e) for e in valid_ends)
        state = (s, None)
        g_score[state] = 0
        heapq.heappush(open_set, (h, 0, next(seq), s, None))

    while open_set:
        _, cost, _, current, cdir = heapq.heappop(open_set)
        state = (current, cdir)

        if current in valid_ends:
            path = [current]
            cur = state
            while cur in came_from:
                cur = came_from[cur]
                path.append(cur[0])
            path.reverse()
            return path

        if cost > g_score.get(state, float("inf")):
            continue

        for nb in _neighbors(current, board):
            if nb in obstacles and nb not in valid_ends:
                continue
            ndir = (nb[0] - current[0], nb[1] - current[1])
            step = 1.0 + surcharge.get(nb, 0.0)
            if cdir is not None and ndir != cdir:
                step += bend_penalty
            new_cost = cost + step
            nstate = (nb, ndir)
            if new_cost < g_score.get(nstate, float("inf")):
                g_score[nstate] = new_cost
                came_from[nstate] = state
                h = min(_manhattan(nb, e) for e in valid_ends)
                heapq.heappush(
                    open_set, (new_cost + h, new_cost, next(seq), nb, ndir)
                )

    return None


# ── Layered (two-sided) A* — jumper support ─────────────────────────

# Grid layer 0 is the base routing layer, layer 1 the jumper layer.
# A jumper is a run of wire on layer 1 that hops *over* whatever sits on
# layer 0 (and vice-versa), soldered down to a hole at each end (a via).

_Node = tuple[int, int, int]   # (row, col, layer)


def _find_path_layered(
    board: Board,
    starts: set[_Node],
    ends: set[_Node],
    hard: set[tuple[int, int]],
    *,
    num_layers: int,
    via_penalty: float,
    bend_penalty: float,
    cell_cost: dict[_Node, float] | None = None,
) -> list[_Node] | None:
    """A* over a stacked grid of *num_layers* copper layers.

    Planar moves cost 1 (+ a bend penalty on direction changes, + any
    ``cell_cost`` surcharge); switching layer at a hole costs *via_penalty*.
    *hard* holes block every layer (component legs / fixed wires go right
    through the board).  Returns a path of ``(row, col, layer)`` nodes, or
    ``None`` if unreachable.  *starts* / *ends* are filtered against *hard*.
    """
    surcharge = cell_cost or {}
    valid_starts = {s for s in starts if (s[0], s[1]) not in hard}
    valid_ends = {e for e in ends if (e[0], e[1]) not in hard}
    if not valid_starts or not valid_ends:
        return None
    overlap = valid_starts & valid_ends
    if overlap:
        return [next(iter(overlap))]

    seq = count()
    Dir = tuple[int, int] | None
    open_set: list[tuple[float, float, int, _Node, Dir]] = []
    came_from: dict[tuple[_Node, Dir], tuple[_Node, Dir]] = {}
    g_score: dict[tuple[_Node, Dir], float] = {}

    def h_of(node: _Node) -> int:
        r, c, _ = node
        return min(abs(r - er) + abs(c - ec) for er, ec, _ in valid_ends)

    for s in valid_starts:
        g_score[(s, None)] = 0
        heapq.heappush(open_set, (h_of(s), 0, next(seq), s, None))

    while open_set:
        _, cost, _, current, cdir = heapq.heappop(open_set)
        state = (current, cdir)
        if current in valid_ends:
            path = [current]
            cur = state
            while cur in came_from:
                cur = came_from[cur]
                path.append(cur[0])
            path.reverse()
            return path
        if cost > g_score.get(state, float("inf")):
            continue

        r, c, layer = current
        # Planar neighbours on the same layer.
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nb = (r + dr, c + dc, layer)
            if not board.in_bounds(nb[0], nb[1]):
                continue
            if (nb[0], nb[1]) in hard and nb not in valid_ends:
                continue
            ndir = (dr, dc)
            step = 1.0 + surcharge.get(nb, 0.0)
            if cdir is not None and ndir != cdir:
                step += bend_penalty
            _relax(open_set, came_from, g_score, seq,
                   state, (nb, ndir), cost + step, h_of(nb))
        # Vertical move: switch layer at this hole (a via).
        for nl in range(num_layers):
            if nl == layer:
                continue
            nb = (r, c, nl)
            step = via_penalty + surcharge.get(nb, 0.0)
            # A via keeps the planar travel direction (it does not turn).
            _relax(open_set, came_from, g_score, seq,
                   state, (nb, cdir), cost + step, h_of(nb))

    return None


def _relax(open_set, came_from, g_score, seq, state, nstate, new_cost, h):
    """A* edge relaxation shared by the planar and via moves."""
    if new_cost < g_score.get(nstate, float("inf")):
        g_score[nstate] = new_cost
        came_from[nstate] = state
        heapq.heappush(open_set, (new_cost + h, new_cost, next(seq),
                                  nstate[0], nstate[1]))


def _split_layers(path: list[_Node]) -> list[tuple[int, list[tuple[int, int]]]]:
    """Split a layered path into ``(layer, [(row, col), ...])`` runs.

    Adjacent runs share the via hole (the layer-change point is the last
    hole of one run and the first of the next), so each becomes a wire
    segment soldered at both ends.
    """
    runs: list[tuple[int, list[tuple[int, int]]]] = []
    cur_layer = path[0][2]
    cur: list[tuple[int, int]] = [(path[0][0], path[0][1])]
    for r, c, layer in path[1:]:
        if layer == cur_layer:
            cur.append((r, c))
        else:
            runs.append((cur_layer, cur))
            cur_layer = layer
            cur = [(r, c)]
    runs.append((cur_layer, cur))
    return runs


# ── Strip-aware grouping ────────────────────────────────────────────


def _group_pads_by_strip(
    board: Board, pads: list[tuple[int, int]]
) -> list[set[tuple[int, int]]]:
    """Group pads that share a breadboard strip (already connected).

    On perfboard each pad is its own group.
    """
    strip_to_idx: dict[frozenset[tuple[int, int]], int] = {}
    groups: list[set[tuple[int, int]]] = []

    for pad in pads:
        key = board.connected_strip(*pad)
        if key in strip_to_idx:
            groups[strip_to_idx[key]].add(pad)
        else:
            strip_to_idx[key] = len(groups)
            groups.append({pad})

    return groups


def _group_holes(
    board: Board, groups: list[set[tuple[int, int]]]
) -> list[set[tuple[int, int]]]:
    """Expand each pad group to include all strip holes (reachable starts)."""
    result: list[set[tuple[int, int]]] = []
    for group in groups:
        holes: set[tuple[int, int]] = set()
        for pad in group:
            holes.update(board.connected_strip(*pad))
        result.append(holes)
    return result


# ── MST on groups ───────────────────────────────────────────────────


def _mst_edges_groups(
    group_holes: list[set[tuple[int, int]]],
) -> list[tuple[int, int]]:
    """Prim's MST over groups.  Returns list of (group_idx_a, group_idx_b)."""
    n = len(group_holes)
    if n <= 1:
        return []
    if n == 2:
        return [(0, 1)]

    in_tree = {0}
    edges: list[tuple[int, int]] = []
    remaining = set(range(1, n))

    while remaining:
        best: tuple[int, int] | None = None
        best_d = float("inf")
        for i in in_tree:
            for j in remaining:
                d = _min_dist_sets(group_holes[i], group_holes[j])
                if d < best_d:
                    best_d = d
                    best = (i, j)
        assert best is not None
        edges.append(best)
        in_tree.add(best[1])
        remaining.remove(best[1])

    return edges


# ── Single-net routing ──────────────────────────────────────────────


def route_net(
    board: Board,
    pads: list[tuple[int, int]],
    obstacles: set[tuple[int, int]],
    net: str,
    layer: str = "B.Cu",
    *,
    bend_penalty: float = 0,
    cell_cost: dict[tuple[int, int], float] | None = None,
) -> list[Wire]:
    """Route a single net (2+ pads).

    Strip-aware: on breadboards pads in the same strip are already
    connected and need no wire.  Routing uses multi-source / multi-target
    A* between strip groups.

    Modifies *obstacles* in-place so successive calls see routed paths.
    On breadboards, entire strips touched by the route are claimed.
    """
    if len(pads) < 2:
        return []

    pad_set = set(pads)

    # 1. Group pads that share a strip (already electrically connected)
    groups = _group_pads_by_strip(board, list(pad_set))
    if len(groups) <= 1:
        return []

    # 2. Expand each group to its strip holes
    gh = _group_holes(board, groups)

    # 3. Collect all holes belonging to this net's strips
    own_holes: set[tuple[int, int]] = set()
    for holes in gh:
        own_holes.update(holes)

    # 4. Working obstacle set: everything except our own holes
    blocked = obstacles - own_holes

    # 5. MST on groups
    mst = _mst_edges_groups(gh)
    wires: list[Wire] = []

    for gi, gj in mst:
        path = find_path(
            board, gh[gi], gh[gj], blocked,
            bend_penalty=bend_penalty, cell_cost=cell_cost,
        )
        if path is None:
            raise ValueError(
                f"Net '{net}': no path between pad groups"
            )
        wires.append(Wire(net=net, path=path, layer=layer))
        # Claim all strips along this path
        for r, c in path:
            strip = board.connected_strip(r, c)
            own_holes.update(strip)
            blocked -= strip
            # Merge touched strip into both endpoint groups
            gh[gi].update(strip)
            gh[gj].update(strip)

    # 6. Publish claimed holes to caller's obstacle set
    obstacles.update(own_holes)

    return wires


# ── Net ordering ────────────────────────────────────────────────────


def _span(pads: list[tuple[int, int]]) -> int:
    """Sum of each pad's distance to its nearest neighbour — net 'tightness'."""
    if len(pads) < 2:
        return 0
    return sum(min(_manhattan(p, q) for q in pads if q != p) for p in pads)


def _constraint(
    board: Board, pads: list[tuple[int, int]], obstacles: set[tuple[int, int]]
) -> int:
    """How boxed-in a net's pads are: count of blocked immediate neighbours.

    A pad ringed by obstacles (other components, the board edge) has few
    escape routes and should be routed early, before the remaining space
    gets used up.  Higher = more constrained.
    """
    score = 0
    for r, c in pads:
        free = sum(
            1 for nb in _neighbors((r, c), board) if nb not in obstacles
        )
        # 4 = open on all sides; fewer free neighbours ⇒ more constrained.
        score += 4 - free
    return score


# ── Negotiated-congestion parameters ────────────────────────────────
# Calibrated with bench/route_bench.py (--sweep) over all 9 scenarios, full
# 729-combo grid across all six knobs.  Charging congestion harder from the
# start (pfac0 1.0, history_inc 2.0) settles the board in far fewer passes:
# the 3-IC `shiftchain` needs 4 instead of 10 and comes out 11% shorter, and
# every other scenario holds or improves.  via_penalty 6.0 edges out 4.0 once
# that scenario is in the mix.
#
# `max_iterations` is a cap, not a cost: the top three combos are identical
# across 20/40/60 because nothing here needs more than a handful of passes.
# It stays at 40 as headroom for circuits denser than the bench.

_MAX_ITERATIONS = 40        # rip-up/reroute passes before giving up
_PFAC0 = 1.0                # initial present-congestion weight
_PFAC_MULT = 2.0            # how fast congestion gets punished each pass
_HISTORY_INC = 2.0          # permanent surcharge added to overused cells
_VIA_PENALTY = 6.0          # cost of hopping to the jumper layer and back
_LAYER_NAMES = ("B.Cu", "F.Cu")


# ── Multi-net autorouter ────────────────────────────────────────────


class Router:
    """Stateful multi-net autorouter over a single board.

    Holds the board and an obstacle set, routes a batch of connections,
    and records an observable :class:`RouteTrace` of everything it did
    (nets started, wires laid, ripped, rerouted).  The wires it produces
    are returned; adding them to a project is the caller's job.

    On perfboards it uses **negotiated-congestion** routing (PathFinder):
    every net is ripped up and rerouted each pass, overlap between nets is
    allowed but charged a congestion cost that ratchets up over passes, so
    nets that contend for the same holes get pushed apart until the wiring
    is legal (no two nets share a hole).  This resolves ordering deadlocks
    that the old single-pass router could not (e.g. crossing CD4017 Q-nets).

    On breadboards (shared a–e / f–j strips) it falls back to the original
    strip-aware single pass — congestion there is a property of whole
    strips, not individual holes.
    """

    def __init__(
        self,
        board: Board,
        *,
        layer: str = "B.Cu",
        bend_penalty: float = 2.0,
        num_layers: int = 2,
        via_penalty: float = _VIA_PENALTY,
        max_iterations: int = _MAX_ITERATIONS,
        pfac0: float = _PFAC0,
        pfac_mult: float = _PFAC_MULT,
        history_inc: float = _HISTORY_INC,
    ):
        self.board = board
        self.layer = layer                  # base routing layer
        self.bend_penalty = bend_penalty
        self.num_layers = num_layers
        self.via_penalty = via_penalty
        # Negotiated-congestion knobs (see _route_negotiated / route_bench).
        self.max_iterations = max_iterations
        self.pfac0 = pfac0
        self.pfac_mult = pfac_mult
        self.history_inc = history_inc
        # Layer 0 is the base layer, layer 1 the jumper layer.
        self._layer_names = (layer, "F.Cu" if layer == "B.Cu" else "B.Cu")
        self.trace = RouteTrace()
        self._obstacles: set[tuple[int, int]] = set()
        # Holes physically taken by a leg or a wire end (breadboard jumpers
        # need a free hole at both ends; strips only say what is connected).
        self._taken: set[tuple[int, int]] = set()

    def seed_obstacles(self, project: Project) -> None:
        """Mark component pins and existing wires as blocked (strip-aware)."""
        for comp in project.components:
            for _, r, c in comp.pin_positions():
                self._obstacles.update(self.board.connected_strip(r, c))
                self._taken.add((r, c))
        for wire in project.wires:
            for r, c in wire.path:
                self._obstacles.update(self.board.connected_strip(r, c))
            if wire.path:
                self._taken.update({tuple(wire.path[0]), tuple(wire.path[-1])})

    def route(
        self, connections: dict[str, list[tuple[int, int]]]
    ) -> list[Wire]:
        """Route every connection; return all wires, record the trace.

        Raises:
            ValueError: If a net cannot be routed.
        """
        routable = {n: p for n, p in connections.items() if len(p) >= 2}
        # Breadboards: strips make per-hole congestion meaningless — keep
        # the strip-aware single pass.  Perfboards: negotiated congestion.
        if self.board.has_strips:
            wires = self._route_legacy(routable)
        else:
            wires = self._route_negotiated(routable)
        self.trace.emit(EventKind.ROUTE_COMPLETE, info=f"{len(wires)} wires")
        return wires

    def _net_order(
        self, connections: dict[str, list[tuple[int, int]]]
    ) -> list[str]:
        """Most-constrained nets first, tightest as tie-break."""
        return sorted(
            connections,
            key=lambda n: (
                -_constraint(self.board, connections[n], self._obstacles),
                _span(connections[n]),
            ),
        )

    # ── Legacy single pass (breadboards) ────────────────────────────

    def _route_legacy(
        self, connections: dict[str, list[tuple[int, int]]]
    ) -> list[Wire]:
        all_wires: list[Wire] = []
        # A trace may never run through a power rail: every hole of a rail
        # is the same node, so passing through would short the net to it.
        # Rails are reached only by the straight jumpers of _rail_jumpers().
        self._obstacles |= {(r, c) for r in self.board.bus_rows
                            for c in range(self.board.cols)}
        for net_name in self._net_order(connections):
            self.trace.emit(EventKind.NET_STARTED, net=net_name)
            try:
                net_wires = self._rail_jumpers(connections[net_name], net_name)
                rest = self._after_rails(connections[net_name], net_wires)
                net_wires += route_net(
                    self.board, rest, self._obstacles,
                    net_name, self.layer, bend_penalty=self.bend_penalty,
                )
            except ValueError as exc:
                self.trace.emit(
                    EventKind.NET_FAILED, net=net_name, info=str(exc)
                )
                raise
            for w in net_wires:
                self.trace.emit(
                    EventKind.WIRE_ADDED, net=net_name, path=w.path,
                    layer=w.layer,
                )
            self.trace.emit(EventKind.NET_ROUTED, net=net_name)
            all_wires.extend(net_wires)
        return all_wires

    # ── Power rails (breadboards with rails) ────────────────────────

    def _rail_jumpers(
        self, pads: list[tuple[int, int]], net: str
    ) -> list[Wire]:
        """Tie every strip of a net to its power rail with a straight jumper.

        A breadboard jumper flies *over* the board: it only touches its two
        end holes.  Routing it like a trace through the holes would have to
        cross the neighbouring rail and claim it — a short.  So a rail
        connection is one straight jumper from the nearest free hole of the
        strip to the rail hole in the same column.
        """
        board = self.board
        if not board.bus_rows:
            return []
        groups = _group_pads_by_strip(board, list(set(pads)))
        rails = [g for g in groups if next(iter(g))[0] in board.bus_rows]
        if not rails:
            return []
        rail_row = next(iter(rails[0]))[0]
        wires: list[Wire] = []
        others = [g for g in groups if g is not rails[0]]
        for group in others:
            strip = set()
            for pad in group:
                strip |= board.connected_strip(*pad)
            best = None
            for (r, c) in strip:
                if (r, c) in self._taken or (rail_row, c) in self._taken:
                    continue
                pad_col = min(abs(c - pc) for _, pc in group)
                key = (abs(r - rail_row), pad_col, c)
                if best is None or key < best[0]:
                    best = (key, (r, c), (rail_row, c))
            if best is None:
                raise ValueError(f"Net '{net}': no free hole for a rail jumper")
            _, a, b = best
            wires.append(Wire(net=net, path=[a, b], layer=self.layer))
            self._taken.update({a, b})
            self._obstacles |= board.connected_strip(*a)
        return wires

    @staticmethod
    def _after_rails(pads, rail_wires):
        """Pads still to be routed once rail jumpers are in place."""
        if not rail_wires:
            return pads
        return []        # every strip of the net now hangs on the rail

    # ── Negotiated congestion (perfboards) ──────────────────────────

    def _route_net_soft(
        self,
        net: str,
        pads: list[tuple[int, int]],
        cell_cost: dict[_Node, float],
    ) -> tuple[list[Wire], set[_Node]] | tuple[None, None]:
        """Route one net through *soft* costs (no hard-blocking by peers).

        Other nets' holes are not obstacles here — they show up as
        ``cell_cost`` surcharges, keyed per ``(row, col, layer)`` so a wire
        may cross another by hopping to the jumper layer.  Only fixed
        obstacles (foreign component pins, pre-existing wires) hard-block,
        on every layer.

        Returns ``(wires, used)`` where *wires* is the net split into
        per-layer segments and *used* is every ``(row, col, layer)`` node
        it occupies (a via occupies both layers at its hole), or
        ``(None, None)`` if the net is unroutable.
        """
        groups = _group_pads_by_strip(self.board, list(set(pads)))
        if len(groups) <= 1:
            return [], set()
        gh = _group_holes(self.board, groups)
        own_holes: set[tuple[int, int]] = set()
        for holes in gh:
            own_holes.update(holes)
        hard = self._obstacles - own_holes

        # Wires enter/leave a hole on the base layer (where they solder);
        # the jumper layer is only used to hop over things in between.
        def base_nodes(holes: set[tuple[int, int]]) -> set[_Node]:
            return {(r, c, 0) for (r, c) in holes}

        wires: list[Wire] = []
        used: set[_Node] = set()

        # Shortest-path heuristic for a rectilinear Steiner tree: grow the
        # net's tree one terminal at a time.  Each step connects the closest
        # not-yet-joined terminal group to the *whole* current tree (not just
        # to a pad), so a branch can tap the tree at any hole it already runs
        # through — a Steiner point off the pads — which shortens the total
        # over a plain MST that may only branch at pads.
        connected = [False] * len(gh)
        tree_holes: set[tuple[int, int]] = set(gh[0])
        connected[0] = True
        joined = 1

        while joined < len(gh):
            nxt = min(
                (j for j in range(len(gh)) if not connected[j]),
                key=lambda j: _min_dist_sets(tree_holes, gh[j]),
            )
            path = _find_path_layered(
                self.board, base_nodes(tree_holes), base_nodes(gh[nxt]), hard,
                num_layers=self.num_layers, via_penalty=self.via_penalty,
                bend_penalty=self.bend_penalty, cell_cost=cell_cost,
            )
            if path is None:
                return None, None
            for layer_idx, seg in _split_layers(path):
                if len(seg) >= 2:
                    wires.append(Wire(
                        net=net, path=seg, layer=self._layer_names[layer_idx]
                    ))
            used.update(path)
            # Every hole the branch touched joins the tree, so the next
            # terminal may connect to it (this is what creates Steiner points).
            tree_holes.update((r, c) for r, c, _ in path)
            tree_holes.update(gh[nxt])
            connected[nxt] = True
            joined += 1

        return wires, used

    def _route_negotiated(
        self, connections: dict[str, list[tuple[int, int]]]
    ) -> list[Wire]:
        order = self._net_order(connections)
        for net in order:
            self.trace.emit(EventKind.NET_STARTED, net=net)

        # Terminal pads (and their strips) per net.  A hole shared by two
        # nets is an intentional junction — not a short — only when it is a
        # declared terminal of *every* net meeting there (the same node split
        # across separate connect() calls).  A net merely routing *through*
        # another net's pad is still a short.
        terminals: dict[str, set[tuple[int, int]]] = {}
        for net, pads in connections.items():
            holes: set[tuple[int, int]] = set()
            for r, c in pads:
                holes.update(self.board.connected_strip(r, c))
            terminals[net] = holes

        def is_short(cell: _Node, nets_here: set[str]) -> bool:
            rc = (cell[0], cell[1])
            return any(rc not in terminals[n] for n in nets_here)

        history: dict[tuple[int, int], float] = defaultdict(float)
        occupancy: dict[tuple[int, int], set[str]] = defaultdict(set)
        routes: dict[str, list[Wire]] = {}   # net -> current wires
        used_by: dict[str, set[tuple[int, int]]] = {}
        failed: set[str] = set()
        pfac = self.pfac0
        overused: list[tuple[int, int]] = []

        for it in range(self.max_iterations):
            self.trace.emit(EventKind.ITERATION_STARTED, iteration=it)
            for net in order:
                old = routes.get(net)
                # Rip the net out of the occupancy map before rerouting it.
                if old is not None:
                    for cell in used_by[net]:
                        occupancy[cell].discard(net)

                cost = {c: pfac * len(s) for c, s in occupancy.items() if s}
                for c, h in history.items():
                    if h:
                        cost[c] = cost.get(c, 0.0) + h

                wires, used = self._route_net_soft(net, connections[net], cost)
                if wires is None:
                    failed.add(net)
                    routes.pop(net, None)
                    used_by.pop(net, None)
                    if old is None:
                        self.trace.emit(EventKind.NET_FAILED, iteration=it,
                                        net=net)
                    continue

                failed.discard(net)
                # Compare layer too: hopping the same path onto the jumper
                # layer is a reroute worth showing, even if the (r,c) match.
                changed = old is None or (
                    [(w.path, w.layer) for w in old]
                    != [(w.path, w.layer) for w in wires]
                )
                routes[net] = wires
                used_by[net] = used
                for cell in used:
                    occupancy[cell].add(net)

                if it == 0:
                    for w in wires:
                        self.trace.emit(EventKind.WIRE_ADDED, iteration=it,
                                        net=net, path=w.path, layer=w.layer)
                elif changed:
                    for w in (old or []):
                        self.trace.emit(EventKind.WIRE_RIPPED, iteration=it,
                                        net=net, path=w.path, layer=w.layer)
                    for w in wires:
                        self.trace.emit(EventKind.WIRE_REROUTED, iteration=it,
                                        net=net, path=w.path, layer=w.layer)

            overused = [
                c for c, s in occupancy.items()
                if len(s) > 1 and is_short(c, s)
            ]
            if not overused and not failed:
                break

            for c in overused:
                history[c] += self.history_inc
            pfac *= self.pfac_mult

        if failed:
            raise ValueError(
                f"Could not route net(s): {', '.join(sorted(failed))}"
            )
        if overused:
            raise ValueError(
                "Could not resolve wire crossings on a single layer "
                f"({len(overused)} contested holes); needs a jumper layer"
            )

        for net in order:
            self.trace.emit(EventKind.NET_ROUTED, net=net)
        return [w for net in order for w in routes.get(net, [])]


def autoroute(
    project: Project,
    connections: dict[str, list[tuple[int, int]]],
    layer: str = "B.Cu",
    *,
    trace: RouteTrace | None = None,
) -> list[Wire]:
    """Auto-route all specified connections and add them to *project*.

    Works on both perfboards (hole-level routing) and breadboards
    (strip-level routing with multi-source A*).

    Args:
        project: Project with placed components (and optional existing wires).
        connections: ``{net_name: [pad1, pad2, ...]}`` — pads to connect.
        layer: PCB layer for new traces (default ``"B.Cu"``).
        trace: If given, the run's :class:`RouteTrace` events are copied
            into it (for step-by-step / video export).

    Returns:
        All generated :class:`Wire` objects (already added to *project*).

    Raises:
        ValueError: If any net cannot be routed.
    """
    router = Router(project.board, layer=layer)
    router.seed_obstacles(project)
    wires = router.route(connections)
    for w in wires:
        project.add_wire(w)
    if trace is not None:
        trace.events.extend(router.trace.events)
    return wires
