# Routing

```python
pb.autoroute()
```

That is the whole interface. This page is about what happens behind it, and
what to do when the result is not what you wanted.

For the theory — A\*, spanning trees versus Steiner trees, negotiated
congestion — see {doc}`../theory/routing-theory`. For a walk through the
actual code, {doc}`../theory/algorithms`.

## What the router does

Perfboards route with **negotiated congestion**, the PathFinder algorithm.
The shape of it:

1. Route every net with A\*, **ignoring collisions**. Nets are allowed to
   sit on top of each other.
2. Charge a price for every shared hole. Rip up all the nets and route them
   again, now paying that price.
3. Raise the price and repeat, keeping a permanent *history* surcharge on
   holes that have been fought over before.
4. Stop when nothing overlaps.

The insight is that nets negotiate rather than compete. A net that has an
easy detour takes it, because the contested hole got expensive; a net with
no alternative keeps the hole and pays. Fixing conflicts one at a time, in
a fixed order, gives worse results — whoever routes first wins, regardless
of who needed it more.

Multi-pin nets are built as **Steiner trees** rather than minimum spanning
trees: the tree grows terminal by terminal, and each new terminal connects
to the *whole existing tree*, not just to the nearest pad. Branches can
therefore fork at any hole, which is shorter — a three-terminal T costs 8
steps instead of 10.

**Two layers.** `B.Cu` is the base, the solder side. Where traces must
cross, the router hops to `F.Cu` — a component-side jumper wire that
bridges over the base-side trace — and hops back. Each hop costs
`via_penalty`, so jumpers appear where they earn their keep. In the SVG
they are drawn over the base layer with a casing and hollow via rings, so
you can see the bridge.

**Breadboards** take a different path, because the pre-connected strips do
most of the work already: the router ties strips together with jumper wires
that touch only their two end holes. It prefers short, straight wires, avoids
crossings, and keeps clear of legs and ICs. A net fails only if one of its
strips has no free hole left.

## Steering it

If a run matters, route it yourself first — hand-drawn wires are obstacles
the router will respect:

```python
pb.wire("U1.OUT", (10, 5), (10, 12), "D1.1", color="green")
pb.autoroute()      # everything else routes around it
```

If the board is too crowded, give the router more room. Perfboard is cheap
and a larger board routes better and solders more easily.

If the placement is the problem, fix the placement rather than the routing
— see {doc}`placement`.

## The knobs

Tunables live in `Router.__init__` and are injectable, so you can override
them per run:

```python
from kiedit.core.router import Router

router = Router(project.board, via_penalty=10.0, bend_penalty=4.0)
router.seed_obstacles(project)      # existing pins and wires block the grid
wires = router.route(connections)
for w in wires:
    project.add_wire(w)
```

The module-level {func}`~kiedit.core.router.autoroute` does exactly this
with the defaults; drop to `Router` when you want to override a knob.

| Knob | Default | What it does |
|---|---|---|
| `bend_penalty` | 2.0 | Cost of a direction change. Higher → straighter, longer runs |
| `via_penalty` | 6.0 | Cost of hopping to the jumper layer and back. Higher → fewer jumpers |
| `pfac0` | 1.0 | Initial price of a shared hole |
| `pfac_mult` | 2.0 | How fast that price escalates each pass |
| `history_inc` | 2.0 | Permanent surcharge added to a hole that stays contested |
| `max_iterations` | 40 | Passes before giving up |

The defaults are not guesses — they come from a grid sweep over nine
benchmark scenarios. Charging congestion hard from the start turned out to
settle boards in far fewer passes than easing into it.

## Tuning for your own circuits

`bench/route_bench.py` is the rig used to pick those defaults, and you can
point it at your own designs:

```bash
PYTHONPATH=. python bench/route_bench.py                    # baseline table
PYTHONPATH=. python bench/route_bench.py --sweep            # full grid (~3 min)
PYTHONPATH=. python bench/route_bench.py --sweep --knobs pfac0 history_inc
PYTHONPATH=. python bench/route_bench.py --scenarios shiftchain
```

It reports copper length, jumper count, bends, passes and runtime per
scenario, and ranks parameter sets across all of them by a combined score.

Add your own circuit by registering a `() -> (Project, connections)` builder
in `SCENARIOS`; add a knob to the sweep by listing it in `DEFAULT_GRID`.

:::{note}
`max_iterations` is a *cap*, not a cost — none of the current scenarios
needs more than a handful of passes, so sweeping it changes nothing. It
earns its place only as insurance against a parameter set that looks good
because it gave up early.
:::

## Watching it work

The router emits an event stream rather than only a result:

```python
from kiedit.core.route_trace import RouteTrace
from kiedit.core.router import autoroute

trace = RouteTrace()
autoroute(project, connections, trace=trace)

for event in trace.events:
    print(event)        # wire_added / wire_ripped / wire_rerouted / ...
```

This is what makes the {doc}`story export <story>` possible — the rip-up
and retry is the interesting part to watch, and it would be lost if the
router only returned its final answer.
