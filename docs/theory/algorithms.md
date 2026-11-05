# Algorithms in detail

A guided tour through every algorithm in the KiEdit code: how each one
works, worked mini-examples, and the subtle design decisions. The emphasis
is on the router (`kiedit/core/router.py`), followed by the smaller
algorithms elsewhere.

:::{note}
For the *theory* behind routing — A\*, MST versus Steiner, PathFinder,
layers and vias, with sources — see {doc}`routing-theory`. This document
describes how the **actual code** works.
:::

---

## A. A\* — `find_path()`

### The problem

Shortest route from `start` to `end` on the hole grid, Manhattan steps only
(up/down/left/right), around obstacles, as straight as possible.

### The decisive trick: direction in the state

Ordinary A\* has "current cell" as its state. Here the state is a **pair**,
`(cell, incoming_direction)`:

```python
g_score: dict[tuple[tuple[int, int], Dir], float]
```

**Why?** Because of the bend penalty. What it costs to *leave* a cell
depends on which direction you *arrived* from — a change of direction costs
extra:

```python
ndir = (nb[0] - current[0], nb[1] - current[1])
step = 1.0 + surcharge.get(nb, 0.0)
if cdir is not None and ndir != cdir:          # direction change?
    step += bend_penalty
```

If the direction were *not* part of the state, A\* could not count the bend
costs correctly — it would "forget" how it entered a cell. The price is a
state space up to 4× larger (one cell × up to four incoming directions).
Correctness beats thrift here.

### The A\* mechanics, step by step

1. **Start states** — each start with direction `None`, `g=0`, pushed onto
   the heap with priority `h` (Manhattan to the nearest target).
2. **Heap entry** — `(f, g, seq, cell, direction)`, where `f = g + h`.
3. **Pop** the cheapest. Target reached (`current in valid_ends`)? Trace
   the path back via `came_from` and reverse it.
4. **Stale check** — if the popped `cost` is worse than the best known
   `g_score[state]`, skip it (lazy deletion instead of decrease-key).
5. **Relax neighbours** — compute new costs for each free neighbour, and if
   better, update `g_score`/`came_from` and push.

### Three subtleties that are easy to miss

**The tie-breaker `seq = count()`.** Without it, Python would try to
compare the next tuple elements (cells, directions) when `f` and `g` are
equal — which is pointless work and produces ordering flicker. `seq` is a
strictly increasing counter, so the heap never compares further than that
(stable FIFO ordering).

**Multi-source / multi-target.** `start` and `end` may be *sets*. A single
tuple is *always* considered valid (an explicit choice by the caller),
while a set is filtered against obstacles (`set(start) - obstacles`). The
heuristic takes the minimum over all targets. We need this for strips
(every hole of a breadboard strip is a valid start) and for MST groups.

**Admissibility / optimality.** The heuristic is pure Manhattan distance —
it *ignores* bend and cell costs. It therefore never overestimates the true
cost, so A\* stays admissible and finds the true optimum. Folding bend
costs into `h` would require care not to overestimate.

**Complexity:** `O(V log V)` with `V = cells × 4 directions`.

---

## B. Two-layer A\* with vias — `_find_path_layered()`

### The problem

Crossing nets cannot be resolved on a single layer. The solution is a
**second layer** (`F.Cu`, the component side) carrying a jumper wire.

### The construction: a 3D grid

Nodes are now `(row, col, layer)`. There are two kinds of move.

**Planar moves** — as before, but on the *same* layer:

```python
nb = (r + dr, c + dc, layer)   # layer unchanged
step = 1.0 + surcharge + (bend_penalty if the direction changed)
```

**Vertical moves = vias** — change layer at the same hole:

```python
nb = (r, c, nl)            # same (r, c), different layer
step = via_penalty + surcharge
# a via keeps the planar travel direction (it does not turn) → cdir unchanged
```

The `via_penalty` (default 6.0) is the whole lever: vias are expensive, so
the router only escapes to the second layer when the detour on the base
layer would be even more expensive — or impossible.

**`hard`** — component legs and foreign wires block *every* layer (they
"go through the board"). Start and target are therefore filtered against
`hard`.

`_relax()` is just the shared edge relaxation, used by both planar moves
and vias.

### Splitting the 3D path into wires — `_split_layers()`

A\* returns a node path such as
`(0,1,0) → (0,1,1) → (1,1,1) → (2,1,1) → (2,1,0)`. That is *one* logical
path, but physically it is: base segment → via up → jumper on `F.Cu` → via
down → base segment. `_split_layers` walks it and cuts at every layer
change:

```python
runs.append((cur_layer, cur))   # close off a run at each change
```

Crucially, **the via hole belongs to both runs** — it is the last hole of
one and the first of the next — so every segment is soldered down at a hole
at both ends. Each run with ≥ 2 holes becomes a `Wire` on the appropriate
layer.

---

## C. Minimum spanning tree (Prim) — `_mst_edges_groups()`

### The problem

A net with three or more pads (GND at six places, say) has to be connected
as a tree. Which pairs do we connect?

### Prim's algorithm

Classic greedy: start with group 0 in the tree, then repeatedly add the
*nearest* group still missing.

```python
in_tree = {0}; remaining = {1..n-1}
while remaining:
    # cheapest edge from a tree group to a remaining group
    best = min over (i in in_tree, j in remaining) of dist(i, j)
    edges.append(best); in_tree.add(best.j); remaining.remove(best.j)
```

**Distance between groups** (`_min_dist_sets`) is the smallest Manhattan
distance between *any* pair of holes from the two groups. Groups are sets
because a pad on a breadboard represents a whole strip.

**Why an MST rather than everything-to-everything?** An MST connects `n`
points with exactly `n − 1` edges at minimal total straight-line distance —
no cycles, no redundancy.

:::{note}
On perfboards this MST topology is only the starting point. The actual
routing in `_route_net_soft` grows a **Steiner tree** on top of it, letting
branches fork at any hole rather than only at pads — see section F. The
strip-aware breadboard path still uses `_mst_edges_groups` directly.
:::

**Complexity:** naively `O(n² · |group|²)` per pass — but `n` (pads per
net) is small, so it does not matter.

---

## D. Strip grouping (breadboard) — `_group_pads_by_strip` / `_group_holes`

This is the mechanism that serves breadboard and perfboard with *one*
piece of logic.

```python
for pad in pads:
    key = board.connected_strip(*pad)   # perfboard: {pad}; breadboard: half column
    # pads with the same key → same group
```

- On a **perfboard** every `key` has one element, so each pad is its own
  group and the MST connects them all.
- On a **breadboard** pads in the same strip share a `key`, so they land in
  *one* group and need *no* wire — the substrate already connects them.

`_group_holes` then expands each group to *all* the holes of its strips, so
A\* can dock at any free hole of the strip (multi-source).

---

## E. Net ordering — `_constraint` and `_span`

Which net first? Two heuristics, combined in `_net_order`.

**`_constraint` — "how boxed in are the pads?"**

```python
score += 4 - free_neighbors   # 4 = open on all sides; fewer free = more constrained
```

A pad ringed by obstacles has few escape routes, so it is **routed first**,
while there is still room.

**`_span` — "how compact is the net?"** (tie-breaker)

```python
sum(minimum Manhattan distance from each pad to its nearest neighbour)
```

Tighter nets first.

```python
return sorted(connections, key=lambda n: (-_constraint(...), _span(...)))
```

The constraint is negated because "more constrained" should come first.
This ordering matters less in **negotiated** mode than it used to — every
net is re-laid on every pass anyway — but it gives a good starting state.

---

## F. Negotiated congestion / PathFinder — `_route_negotiated()`

This is the heart of it. It solves what the old single pass could not: nets
whose best routes block each other (the crossing CD4017 Q outputs).

### The core idea (PathFinder, McMurchie & Ebeling 1995)

Rather than forcing nets hard around each other, **let them overlap at
first** and make overlap progressively more expensive until they untangle
by themselves. Two kinds of cost:

- **Present cost** (`pfac`) — "how full is this cell *right now*, in this
  pass". Rises *within* a pass as occupancy grows.
- **History cost** — "how often has this cell been contested *across*
  passes". A permanent, accumulating surcharge.

Present costs resolve local conflicts; history costs break **oscillation**
(two nets forever shoving the same corridor back and forth) — the
repeatedly contested cell becomes permanently so expensive that *one* of
the nets gives way for good.

### The data flow (everything keyed by `(row, col, layer)` nodes)

```python
history:   dict[node, float]        # permanent surcharge
occupancy: dict[node, set[net]]     # which nets currently use the node
routes:    dict[net, [Wire]]        # current wiring per net
used_by:   dict[net, set[node]]     # occupied nodes per net
pfac = pfac0                        # present weight, grows each pass
```

That the keys are **nodes including the layer** is subtle but important:
two nets may share the same hole *provided* they are on different layers.
That is not a conflict — it is exactly the point of jumpers.

### The main loop

```python
for it in range(max_iterations):              # up to 40 passes
    for net in order:
        # 1. RIP UP: take the net out of the occupancy map
        for cell in used_by[net]: occupancy[cell].discard(net)

        # 2. BUILD COSTS: present (pfac × net count) + history
        cost = {c: pfac * len(s) for c, s in occupancy.items() if s}
        for c, h in history.items(): cost[c] += h

        # 3. REROUTE through soft costs (peers do not block hard)
        wires, used = self._route_net_soft(net, connections[net], cost)

        # 4. re-register + trace events (added / ripped + rerouted)
        routes[net] = wires; used_by[net] = used
        for cell in used: occupancy[cell].add(net)

    # 5. CONVERGENCE CHECK
    overused = [c for c, s in occupancy.items() if len(s) > 1 and is_short(c, s)]
    if not overused and not failed: break        # done — collision-free

    # 6. TURN UP THE PENALTIES
    for c in overused: history[c] += history_inc
    pfac *= pfac_mult                            # present costs escalate
```

### The clever `is_short` distinction

Not every shared hole is a short circuit:

```python
def is_short(cell, nets_here):
    rc = (cell[0], cell[1])
    return any(rc not in terminals[n] for n in nets_here)
```

If two nets share a hole that is a declared terminal for *both*, that is an
intended **node** — the same pin named in two `connect()` calls — not a
short. It is only a real short when a net runs *through* another net's pad.
The regression test is
`test_shared_pad_is_a_junction_not_a_short`.

### `_route_net_soft()` — one net through soft costs

Here the difference from hard obstacles blurs:

- **Foreign component legs and old wires** → `hard` (block every layer).
- **Other nets** → only `cell_cost` surcharges (crossable, but expensive).
- The net may dock at its own holes on the base layer (`base_nodes`); the
  jumper layer exists only for hopping over.
- `_find_path_layered` is called per MST edge; afterwards the touched holes
  are merged into *both* end groups, so the next MST edge can dock onto an
  already-routed section. That is what turns the MST topology into a
  Steiner tree — branches fork at arbitrary holes, not just at pads.

### Worked example: the 3×3 crossing

Exactly the case in `test_crossing_resolved_with_jumper`, and also a bench
scenario:

- Net **A**: `(1,0)–(1,2)` — middle row, horizontal.
- Net **B**: `(0,1)–(2,1)` — middle column, vertical.
- They *must* cross at `(1,1)`.

```text
        col 0   col 1   col 2
row 0     .    B-start    .
row 1  A-start  (1,1)   A-end       ← A horizontal, B vertical
row 2     .    B-end      .         ← crossing forced at (1,1)
```

**Pass 0** (`pfac = 1.0`): A is laid first, straight through `(1,1,0)`.
Then B — `(1,1,0)` now costs extra, but a detour costs more, so B lays
itself through `(1,1,0)` as well. Conflict.

**Convergence check**: `occupancy[(1,1,0)] = {A, B}`, and `(1,1)` is a
terminal for neither, so `is_short` fires and it counts as `overused`.
Hence `history[(1,1,0)] += 2.0` and `pfac` doubles.

**Why does no detour help?** A could try to go around the top:
`(1,0) → (0,0) → (0,1) → …`. But `(0,1)` is **B's terminal** — running
through it would itself be a short. The bottom is the same (`(2,1)`). On a
3×3 grid, A's only alternative holes are exactly B's terminals. **There is
no planar solution.**

**Consequence**: over the passes, history makes `(1,1,0)` expensive enough
that paying the `via_penalty` and switching to the **`F.Cu` jumper layer**
at `(1,1)` becomes worthwhile for one of the nets. The bench result is
`len=4`, `jumpers=1`, converging in four passes. That single `F.Cu` bridge
is what the SVG then renders visibly crossing over A.

### Giving up

- A net could not be routed *at all*, not even softly →
  `ValueError("Could not route net(s)…")`.
- Everything routed, but a hole stays contested on *one* layer while
  jumpers are disabled (`num_layers=1`) →
  `ValueError("…needs a jumper layer")`.

---

## G. Observability — `RouteTrace`

Not an "algorithm" in the narrow sense, but the router is deliberately
**observable** rather than a black box. Every step emits a `RouteEvent`
with a monotonically increasing `seq`. The `iterations` property is
`max(event.iteration) + 1` — exactly what the bench reads to measure
"passes to convergence". The whole stream is "the film" for the
step-by-step and video rendering (see {doc}`../guide/story`).

---

## H. Smaller algorithms elsewhere in the code

**Rotation maths** — `Pin.rotated()` in `component.py`: a 90° rotation of a
grid offset via a hard-wired rotation matrix. `R90: (r,c) → (-c,r)`,
`R180: (-r,-c)`, `R270: (c,-r)`. Rows run downward, hence the signs.

**Body footprint** — `Component.body_holes()`: the bounding box over the
rotated pins, which is what a part actually *occupies*. The holes between a
DIP's two pin rows carry no pin, but the package sits on them. Both the
placer and `Project.add_component` ask this one function, so occupancy has
a single answer.

**DIP pin generation** — `_dip_pins()` in `library.py`: produces the
standard IC numbering — left column 1..N/2 top to bottom, right column
N/2+1..N from the *bottom* up (counter-clockwise). `row_span` is the
package width in grid units.

**Union-find netlist** — `build_netlist()` in `netlist.py`: the physical
nets are reconstructed by union-find over `(row, col, layer)` nodes. The
layer in the key is what makes the whole thing work, and the steps are
carefully ordered:

1. **Wires** chain their consecutive holes along the wire's own layer. The
   *endpoints* are recorded as soldered; interior holes are merely passed
   over.
2. **Component pins** join *both* layers at their hole — a through-hole leg
   physically goes through the board.
3. **Vias** join the layers at a hole only where the *same* net runs on
   both layers *and* a wire end is soldered there. A hole where two
   *different* nets meet on the two layers is a jumper crossing and stays
   separate — which is precisely the point of having a jumper layer.

That third rule is the subtle one. Solder fills a hole and conducts through
it, so an endpoint joins the layers while a trace merely passing over does
not. Get it wrong in either direction and you either invent shorts or miss
real ones.

**Simulated annealing placement** — `optimize_placement()` in `placer.py`:
state is `(row, col, rotation)` per component, cost is HPWL, moves are
shift/rotate/jump, and a worse move is accepted with probability
`exp(-ΔC/T)` as `T` cools. Deterministic given a `seed`.

**S-expression parser** — `kicad_import.py`: a small recursive-descent
parser for KiCad's Lisp-like format. `_tokenize` splits into tokens
(treating parentheses and `"…"` strings as units), `_parse_sexpr` builds
recursively nested tuples from them, and `_find_nodes`/`_get_child`
navigate the tree. This is how KiEdit reads real `.kicad_mod` footprints.

**Snapping pads to the grid** — `pads_to_grid()` in `kicad_import.py`:
takes millimetre pad positions from a footprint, divides by `pitch_mm`,
rounds to whole grid steps and normalises to the minimal origin — turning a
real KiCad footprint into a KiEdit `ComponentDef`.

**Bench metrics** — `bench/route_bench.py`:

- `_bends()` counts direction changes by comparing consecutive step vectors
  (`d_prev` versus `d_cur`).
- `score()` is the weighted sum
  `length + 8·jumpers + 0.5·bends + 2·iterations`. Jumpers are expensive
  because each needs two vias and a hop to the component side. A failure
  scores `inf`.
- `sweep()` takes the Cartesian product over the parameter grid
  (`itertools.product`), runs every combination over every scenario, and
  sorts best-first by summed score.

---

*The conceptually densest algorithm is clearly **negotiated congestion**
(section F) — it is what lifts KiEdit's autorouter above a naive
per-net A\*.*
