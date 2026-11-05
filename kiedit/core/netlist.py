"""Geometric netlist extraction.

KiEdit has no explicit netlist — nets are emergent from geometry: which holes
wires touch (per layer) and which component pins sit on those holes.  This
module reconstructs the *physical* nets (the electrically-connected components
of the layout) via union-find, and cross-references them with the *declared*
net names carried on the wires.

A clean design is a 1:1 match between physical and declared nets.  The two
ways it breaks are the core DRC findings:

    one physical net, several declared names   → short circuit
    one declared name, several physical nets   → fragmented net

This is the shared backbone for the rule checker and (later) the KiCad export.
It is layer-aware: two nets crossing at a hole on *different* layers (a jumper
hopping over a trace) are not connected, while a via (the same net on both
layers at a hole) and a through-hole component leg do join the layers.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

_LAYERS = ("B.Cu", "F.Cu")
_Node = tuple[int, int, str]   # (row, col, layer)


@dataclass
class Net:
    """One physical net — an electrically connected set of holes."""

    holes: set[tuple[int, int]] = field(default_factory=set)
    pins: list[tuple[str, str]] = field(default_factory=list)   # (ref, pin_name)
    declared: set[str] = field(default_factory=set)             # Wire.net names

    @property
    def name(self) -> str:
        """The declared name; ``a/b`` if shorted, ``(unnamed)`` if pin-only."""
        if len(self.declared) == 1:
            return next(iter(self.declared))
        if not self.declared:
            return "(unnamed)"
        return "/".join(sorted(self.declared))

    @property
    def is_short(self) -> bool:
        """Two or more declared nets fused into one conductor."""
        return len(self.declared) > 1

    @property
    def is_connected(self) -> bool:
        """True if this net actually joins ≥2 terminals (not a lone pin/stub)."""
        return bool(self.declared) or len(self.pins) >= 2


@dataclass
class Netlist:
    """All physical nets of a project, with hole/pin lookups."""

    nets: list[Net] = field(default_factory=list)
    _by_node: dict[_Node, Net] = field(default_factory=dict, repr=False)
    _by_pin: dict[tuple[str, str], Net] = field(default_factory=dict, repr=False)

    def net_at(self, row: int, col: int, layer: str | None = None) -> Net | None:
        """The net at a hole, optionally on a specific layer.

        A hole can carry *two* nets — a B.Cu trace with an F.Cu jumper flying
        over it — so callers that know their layer (the PCB export labelling a
        trace) must say which one they mean.  Without a layer the base side
        wins, falling back to the jumper layer, since B.Cu is where the
        board's actual wiring lives.
        """
        if layer is not None:
            return self._by_node.get((row, col, layer))
        for candidate in _LAYERS:
            net = self._by_node.get((row, col, candidate))
            if net is not None:
                return net
        return None

    def nets_at(self, row: int, col: int) -> dict[str, Net]:
        """Every net present at a hole, keyed by layer."""
        return {layer: net
                for layer in _LAYERS
                if (net := self._by_node.get((row, col, layer))) is not None}

    def net_of_pin(self, ref: str, pin: str) -> Net | None:
        return self._by_pin.get((ref, pin))

    def is_pin_connected(self, ref: str, pin: str) -> bool:
        net = self._by_pin.get((ref, pin))
        return net is not None and net.is_connected

    def shorts(self) -> list[Net]:
        """Physical nets fusing two or more declared names."""
        return [n for n in self.nets if n.is_short]

    def fragments(self) -> dict[str, list[Net]]:
        """Declared name → its physical pieces, only where it split in two+."""
        by_name: dict[str, list[Net]] = defaultdict(list)
        for net in self.nets:
            for declared in net.declared:
                by_name[declared].append(net)
        return {name: parts for name, parts in by_name.items() if len(parts) > 1}


def build_netlist(project) -> Netlist:
    """Reconstruct the physical nets of *project* from its geometry."""
    board = project.board
    parent: dict[_Node, _Node] = {}
    node_nets: dict[_Node, set[str]] = defaultdict(set)

    def find(x: _Node) -> _Node:
        parent.setdefault(x, x)
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:           # path compression
            parent[x], x = root, parent[x]
        return root

    def union(a: _Node, b: _Node) -> None:
        parent.setdefault(a, a)
        parent.setdefault(b, b)
        parent[find(a)] = find(b)

    # 1. Wires: chain consecutive holes along the wire's own layer.  A wire's
    #    *endpoints* are soldered into their holes; interior holes are only
    #    passed over.  Solder fills the hole, so endpoints join the layers
    #    (step 3) — interiors don't.
    soldered: dict[tuple[int, int], set[str]] = defaultdict(set)
    for wire in project.wires:
        layer = wire.layer
        prev: _Node | None = None
        for (r, c) in wire.path:
            node = (r, c, layer)
            parent.setdefault(node, node)
            node_nets[node].add(wire.net)
            if prev is not None:
                union(prev, node)
            prev = node
        if wire.path:
            soldered[tuple(wire.path[0])].add(layer)
            soldered[tuple(wire.path[-1])].add(layer)

    # 2. Component pins: a through-hole leg joins both layers at its hole.
    pins_at: dict[tuple[int, int], list[tuple[str, str]]] = defaultdict(list)
    for comp in project.components:
        for name, r, c in comp.pin_positions():
            union((r, c, "B.Cu"), (r, c, "F.Cu"))
            pins_at[(r, c)].append((comp.ref, name))

    # 3. Vias: the layers join at a hole where wires on *both* layers are
    #    soldered into it — one solder joint fills the hole and conducts
    #    through.  That covers the router's jumper vias (the layer-change hole
    #    ends both segments) and, deliberately, two different nets soldered
    #    into one hole: that is a real short and must be found.
    #
    #    Whether the two are the *same* declared net is not consulted, and
    #    must not be: connectivity is emergent from geometry here, so deciding
    #    it from the net names would be circular — a cross-layer short is
    #    precisely the case where the names differ.
    #
    #    A wire merely *passing over* a hole on the other layer is not
    #    soldered there and stays separate; that is the whole point of the
    #    jumper layer.
    for (r, c), layers in soldered.items():
        if len(layers) >= 2:
            union((r, c, "B.Cu"), (r, c, "F.Cu"))

    # 4. Breadboard strips: union active strip-mates on each layer.
    if board.has_strips:
        for node in list(parent):
            r, c, layer = node
            for (mr, mc) in board.connected_strip(r, c):
                if (mr, mc, layer) in parent:
                    union(node, (mr, mc, layer))

    # Collapse layer-nodes into physical nets, keyed by union-find root.
    groups: dict[_Node, Net] = {}
    for node in parent:
        net = groups.setdefault(find(node), Net())
        r, c, _layer = node
        net.holes.add((r, c))
        net.declared |= node_nets.get(node, set())

    netlist = Netlist(nets=list(groups.values()))
    for node in parent:
        netlist._by_node[node] = groups[find(node)]
    for (r, c), pin_list in pins_at.items():
        # A through-hole leg joins both layers (step 2), so either side
        # answers the same net.
        net = netlist.net_at(r, c)
        if net is not None:
            for (ref, name) in pin_list:
                net.pins.append((ref, name))
                netlist._by_pin[(ref, name)] = net
    return netlist
