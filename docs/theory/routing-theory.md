# Routing theory — the ideas behind the KiEdit autorouter

This document explains the theory behind automatic routing from the ground
up, written for someone who does not know the terms yet. It is not a code
manual but a *map of the ideas*, with pointers to our implementation in
`kiedit/core/router.py` and to further reading at the end.

The thread runs in three stages: **(1)** one net with two pads → shortest
path, **(2)** one net with many pads → trees (MST versus Steiner), **(3)**
many nets at once → conflict resolution (rip-up and negotiated congestion).
Then layers and vias, a map to the code, the limitations, a glossary and
the sources.

---

## 0. Vocabulary, to warm up

- **Pad / hole** — a connection point on the board, where you solder. On
  perfboard there is a hole at every grid position.
- **Net** — a set of pads that should be *electrically the same thing*
  (say "GND" or "CLK"). Every pad of a net must be connected.
- **Wire / trace** — the physical connection between holes.
- **Obstacle** — a cell that may not be used (a component leg, an already
  routed foreign wire).
- **Grid** — we work on a regular raster of cells. Movement is horizontal
  and vertical only (**Manhattan** / rectilinear), never diagonal — like
  city blocks in Manhattan.

A **graph** is the abstract form of this: **nodes** (vertices) are the grid
cells, **edges** connect neighbouring cells. A **path** is a sequence of
edges from A to B. A **tree** is a connected, cycle-free graph — exactly
what a net needs: everything connected, nothing duplicated.

---

## 1. Two pads: the shortest path

### 1.1 The Lee algorithm (the original form)

In 1961 C. Y. Lee described "maze routing". Picture pouring water out of
the starting hole. It spreads evenly, wave by wave (distance 1, 2, 3 …),
flows around obstacles, until it reaches the target. Then you walk backward
down the descending numbers → shortest path. That is a **breadth-first
search** (BFS). It is guaranteed to find the shortest path, but it is
wasteful: it floods equally far in *every* direction.

### 1.2 Dijkstra and A\*

**Dijkstra** (1959) generalises this to varying edge costs: nodes are
processed in order of their cheapest known reachability (priority queue /
heap).

**A\*** (Hart, Nilsson, Raphael, 1968) speeds Dijkstra up with a
**heuristic** `h(n)`: an estimate of how far it still is from node `n` to
the target. Instead of searching blindly in all directions, A\* prefers
nodes with a small `f(n) = g(n) + h(n)` (`g` being the cost actually
travelled so far).

The decisive concept is **admissibility**: if `h` *never overestimates* the
true remaining distance, A\* is guaranteed to find the optimal path. On the
Manhattan grid the **Manhattan distance** `|Δrow| + |Δcol|` is the natural
admissible heuristic — it ignores obstacles and is therefore always ≤ the
true distance.

:::{admonition} In KiEdit
:class: tip

`find_path()` in `router.py` is exactly this A\*, with `_manhattan()` as
the heuristic. Heap entries carry a counter `seq` as a tie-breaker, so that
two cells never have to be compared directly when their costs are equal.
:::

### 1.3 Bend penalty

Two paths can be *the same length* while one meanders (many bends) and the
other is a clean "L". Straight wires block less area and look better. The
fix: a small extra cost at every **change of direction**. For that to work,
A\* has to remember the **direction of arrival** — the search state grows
from "cell" to "(cell, direction)". The Manhattan heuristic stays
admissible, since bend penalties are ≥ 0 and only ever add.

:::{admonition} In KiEdit
:class: tip

The `bend_penalty` parameter of `find_path()`; the state is
`(cell, incoming_direction)`. A default of 0 reproduces the old behaviour
exactly.
:::

---

## 2. Many pads in one net: trees

If a net has `N` pads (GND at six components, say) we do not need a path
but a **tree** connecting them all. The question: *which* tree has the
shortest total wire length?

### 2.1 Spanning tree and MST

A **spanning tree** connects all given points without cycles. The
**minimum spanning tree (MST)** is the shortest of those — with one
restriction: **branching happens only at the given points (pads)**.

The classic, simple algorithms (both polynomial, so "easy"):

- **Prim** (1957) — the tree grows from a start node, always attaching the
  cheapest outward edge.
- **Kruskal** (1956) — sort all edges, take the cheapest one that does not
  close a cycle.

:::{admonition} In KiEdit
:class: tip

`_mst_edges_groups()` in `router.py` is Prim over the pad groups.
:::

### 2.2 Steiner trees

Now the improvement. What if we may add **extra branch points anywhere in
space**, not only at pads? Such freely placed nodes are called **Steiner
points**, and the shortest tree they produce is the **Steiner minimum
tree**. On a grid: the **rectilinear Steiner minimum tree (RSMT)**.

**Example** with (row, column) pads `A=(0,0)`, `B=(0,6)`, `C=(3,3)`.

MST — `C` may only dock onto `A` *or* `B`:

```text
      0 1 2 3 4 5 6
  0   A───────────B        A–B = 6
  1               │
  2               │
  3   C···········┘        C–B = 6      → total 12
```

Steiner — a branch `S=(0,3)` in the *middle* of the wire (`S` is not a pad):

```text
      0 1 2 3 4 5 6
  0   A─────S─────B        A–S = 3, S–B = 3
  1         │
  2         │
  3         C              S–C = 3      → total 9
```

The Steiner point saves a quarter of the length here.

### 2.3 Why Steiner is hard (P vs NP, very briefly)

MST is *easy* (polynomial runtime). Finding the optimal **rectilinear
Steiner tree is NP-hard** (Garey & Johnson, 1977) — roughly: no known
algorithm solves *all* cases efficiently (in polynomial time), and the
effort explodes with the number of points. So in practice one uses
**heuristics** and **approximations**.

Two reassuring facts:

- **Hanan grid** (Hanan, 1966) — optimal Steiner points always lie on the
  intersections of the horizontals and verticals through the pads. That
  narrows the search enormously.
- **Steiner ratio** (Hwang, 1976) — in the rectilinear case the MST is at
  most **50 % longer** than the optimal Steiner tree (`MST ≤ 3/2 · RSMT`).
  So MST is never *catastrophically* bad — a solid approximation.

A fast practical RSMT heuristic is **FLUTE** (Chu & Wong, 2008), based on a
lookup table and widely used in real EDA tools.

### 2.4 What KiEdit actually does (a hybrid)

Our router is **not** "pure MST". It is **MST topology plus greedy
multi-source docking**: after every routed MST edge, the group is extended
by *all cells the edge touched* (in `_route_net_soft`). The next edge may
then dock onto the *entire corridor routed so far* (multi-source A\*),
not merely onto the pad — which is effectively a Steiner branch.

In the example above KiEdit therefore does find the **9** (Steiner-optimal)
rather than the 12. Limits remain: the *topology* is fixed in advance, the
docking is order-dependent, and shared multi-backbone shapes (an H with two
Steiner points) are beyond sequential edge routing. A true RSMT step would
be polish, not a required fix.

---

## 3. Many nets at once: conflicts

Now the genuinely hard part. Individually every net is solvable — but they
share the same area. If I route net A first, it may block the only way
through for net B.

### 3.1 The ordering problem

A naive router lays nets in a *fixed order*, each becoming an obstacle for
the next. That was our **old** router. The problem: a bad order leads into
dead ends with no way back. In the CD4017 LED chaser the Q outputs cross
each other unavoidably — unsolvable on one layer, and the old router gave
up.

Two adjustments help but do not suffice:

- **Better ordering** — critical, constrained nets first (pads with few
  free neighbours). See `_constraint()`.
- **Rip-up and retry** — a failed net may *tear up* already routed paths
  and rearrange them.

### 3.2 Negotiated congestion (PathFinder) — the actual trick

The gold standard comes from FPGA routing: **PathFinder** (McMurchie &
Ebeling, 1995). The central, almost paradoxical idea:

> **Let the nets overlap — but charge for it, and make the charge more
> expensive round after round, until the conflicts resolve themselves.**

The mechanics, round by round (a "pass"):

1. Rip up *every* net and route it again — but obstacles are now *soft*:
   crossing a foreign cell is allowed, it merely costs extra.
2. A cell's extra cost has two parts:
   - **Present cost** — proportional to the *current* number of nets on the
     cell, weighted by `pfac`.
   - **History cost** — a *permanent* penalty that grows a little on every
     overused cell after each round.
3. After each round: if no cell is doubly occupied, done. Otherwise
   `history += increment` on the conflict cells, `pfac *= factor` (it gets
   more expensive), next round.

Why does this converge? The **history** is the memory. A cell that is
fought over *again and again* becomes permanently more expensive round by
round — until a detour becomes worthwhile for one of the nets. So the nets
"negotiate" the scarce area among themselves instead of a rigid order
deciding it. Hence the name.

A pleasant side effect for us: this "wire appears, disappears, reappears
elsewhere" is exactly the meditative dynamic the **video export** replays.
That is why the router emits an **event trace** (`route_trace.py`):
`wire_added`, `wire_ripped`, `wire_rerouted`, and so on.

:::{admonition} In KiEdit
:class: tip

`_route_negotiated()`. We use an *additive* simplification of the classic
(multiplicative) PathFinder cost model:
`cell_cost = history + pfac · (number of foreign nets)`.

The constants `_PFAC0`, `_PFAC_MULT`, `_HISTORY_INC`, `_VIA_PENALTY` and
`_MAX_ITERATIONS` are calibrated by a full grid sweep over nine benchmark
scenarios — see `bench/route_bench.py` and {doc}`../guide/routing`.
:::

### 3.3 What is a short — and what is merely a node?

A subtle point, and once a real bug here: two wires sharing a cell are only
a **short** if they belong to *different* nets. If two "nets" share a
**pad** that both have as a terminal (the same electrical node, merely
declared in two `connect()` calls), that is an intended **connection**, not
an error. See `is_short()`.

---

## 4. Multiple layers and vias

One plane is not always enough: some crossings are **planar impossible**
(two crossing "diameters"). The solution is a **second layer**. On
perfboard that is a **jumper wire** on the component side, hopping over the
trace on the solder side.

The model: the grid becomes **three-dimensional** — nodes are
`(row, col, layer)`. A layer change at a hole is a **via** and costs extra
(`via_penalty`). Set the via penalty high enough and the router prefers
*planar detours* where there is room, hopping only when it must (a genuine
crossing).

:::{admonition} In KiEdit
:class: tip

`_find_path_layered()` is the 3D A\*. `_split_layers()` breaks the 3D path
into wire segments per layer (a `B.Cu` trace or an `F.Cu` jumper). Start
and end always lie on the base layer; the jumper layer exists only for
hopping over.
:::

---

## 5. Map to the code

| Theory | Function | File |
|---|---|---|
| A\* shortest path + bends | `find_path` | `router.py` |
| 3D A\* with vias (layers) | `_find_path_layered` | `router.py` |
| 3D path → per-layer segments | `_split_layers` | `router.py` |
| MST over pad groups (Prim) | `_mst_edges_groups` | `router.py` |
| One net, soft costs + Steiner docking | `_route_net_soft` | `router.py` |
| Negotiated congestion (PathFinder) | `_route_negotiated` | `router.py` |
| Net ordering (criticality) | `_constraint` | `router.py` |
| Short versus legitimate node | `is_short` | `router.py` |
| Event trace (for video) | — | `route_trace.py` |
| Jumper wires between strips (breadboard) | `BridgeRouter` | `bridges.py` |

---

## 6. Limitations of our router (as it stands)

- **No global optimum** — A\* is optimal per edge, but the overall result
  is negotiated and greedy, not provably minimal.
- **MST topology rather than full RSMT** — see 2.4.
- **No convergence guarantee** — after `max_iterations` without a solution
  it gives up, even where one theoretically exists.
- **Calibrated on small circuits** — the parameter sweep covers nine
  benchmark scenarios, the largest being three ICs. Bigger designs may want
  re-tuning; `bench/route_bench.py` is the rig for it.
- **Fixed wires block both layers** — existing wires cannot be crossed by a
  jumper, only wires routed fresh in the same run.
- **Breadboards do not use the negotiation machinery** — nets never compete
  for holes there. Each net gets a cheapest spanning tree of jumper wires, and
  nets are re-laid one by one while that lowers the total cost. The result is
  a local optimum, not a proven one.

---

## 7. Glossary

**A\***
: Heuristically accelerated shortest-path search.

**Admissible**
: A heuristic that never overestimates the remaining distance, so A\*
  stays optimal.

**BFS / Lee**
: Breadth-first search; floods evenly, finds the shortest path.

**Dijkstra**
: Shortest paths with arbitrary non-negative edge costs.

**Heuristic**
: An informed estimate of the remaining cost.

**Manhattan distance / rectilinear**
: Horizontal and vertical movement only.

**MST**
: The shortest tree that branches only at pads.

**NP-hard**
: Presumably no efficient (polynomial-time) solution for all cases.

**Net**
: Pads that should be electrically one.

**Negotiated congestion / PathFinder**
: Iterative routing with soft conflict costs that grow over time.

**Rip-up and reroute**
: Tearing up routed wires and laying them again.

**Steiner point / RSMT**
: A freely placed extra branch; yields shorter trees than an MST, but
  NP-hard to optimise.

**Via**
: A layer change at a hole — here, the solder point of a jumper wire.

---

## 8. Sources and further reading

### Gentle introductions (online, highly recommended)

- **Amit Patel, "Introduction to A\*" / Red Blob Games** —
  <https://www.redblobgames.com/pathfinding/a-star/introduction.html>.
  By far the most vivid, interactive introduction to BFS, Dijkstra and A\*.
- **Wikipedia** — "A\* search algorithm", "Minimum spanning tree",
  "Rectilinear Steiner tree", "Lee algorithm". Solid overviews with
  pseudocode.

### Classic papers (the original ideas)

- C. Y. Lee, *"An Algorithm for Path Connections and Its Applications"*,
  IRE Transactions on Electronic Computers, EC-10(3), 1961. — Maze routing.
- P. E. Hart, N. J. Nilsson, B. Raphael, *"A Formal Basis for the Heuristic
  Determination of Minimum Cost Paths"*, IEEE Trans. SSC, 4(2):100–107,
  1968. — A\*.
- E. W. Dijkstra, *"A Note on Two Problems in Connexion with Graphs"*,
  Numerische Mathematik 1, 1959. — Shortest paths.
- R. C. Prim, *"Shortest Connection Networks and Some Generalizations"*,
  Bell System Technical Journal, 1957; J. B. Kruskal, *"On the Shortest
  Spanning Subtree…"*, Proc. AMS, 1956. — MST.
- M. Hanan, *"On Steiner's Problem with Rectilinear Distance"*, SIAM J.
  Appl. Math. 14(2), 1966. — The Hanan grid.
- M. R. Garey, D. S. Johnson, *"The Rectilinear Steiner Tree Problem is
  NP-Complete"*, SIAM J. Appl. Math. 32(4), 1977. — The hardness proof.
- F. K. Hwang, *"On Steiner Minimal Trees with Rectilinear Distance"*,
  SIAM J. Appl. Math. 30(1), 1976. — The 3/2 Steiner ratio.
- L. McMurchie, C. Ebeling, *"PathFinder: A Negotiation-Based
  Performance-Driven Router for FPGAs"*, ACM FPGA Symposium, 1995. —
  Negotiated congestion.
- C. Chu, Y.-C. Wong, *"FLUTE: Fast Lookup Table Based Rectilinear Steiner
  Minimal Tree Algorithm…"*, IEEE TCAD 27(1), 2008. — A practical RSMT
  heuristic.

### Books

- T. H. Cormen, C. E. Leiserson, R. L. Rivest, C. Stein, *"Introduction to
  Algorithms" (CLRS)*, MIT Press. — Chapters on MST (Prim/Kruskal) and
  shortest paths (Dijkstra). The standard entry point to algorithms.
- N. A. Sherwani, *"Algorithms for VLSI Physical Design Automation"*,
  Kluwer/Springer. — Routing chapters (maze, line-probe, global versus
  detailed routing).
- S. M. Sait, H. Youssef, *"VLSI Physical Design Automation: Theory and
  Practice"*, World Scientific.

### Real routers worth looking at

- **KiCad / Freerouting** (<https://freerouting.org>) — the open-source
  autorouter KiCad users reach for; good for comparison.
- **VTR / VPR** (Verilog-to-Routing) — a research FPGA toolchain whose
  router builds directly on PathFinder; source is public.
