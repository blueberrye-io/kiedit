# Placement

Routing can only work with the layout it is given. If two parts that talk
to each other sit at opposite corners, no router will make that wire short.
So KiEdit can position the parts too.

```python
pb.net("GND", "U1.8", "R1.2", "C1.2")
pb.net("VCC", "U1.16", "C1.1", (0, 0))
pb.net("CLK", "U1.14", "SW1.2")

pb.autoplace(fixed=["J1"])
```

One call: the optimiser repositions the movable components, the old wiring
is discarded, and everything is routed afresh.

## It needs logical nets

`autoplace()` works from the **logical** netlist — what *should* be
connected — because the physical one is about to become obsolete. Declare
it with {func}`net() <kiedit.ui.notebook.Perfboard.net>` labels: they stick
to the pin rather than to a hole, so they survive the component moving.

`connect()` calls and hand-drawn wires are honoured too — KiEdit extracts
the logical intent from them. But labels are the natural fit, since a label
never had a position to lose.

Without any logical nets, `autoplace()` raises rather than silently
shuffling parts around.

## How it works

**Simulated annealing** over the grid.

- **State** — `(row, col, rotation)` per movable component.
- **Cost** — **HPWL**, half-perimeter wirelength: for each net, the
  half-perimeter of the bounding box around its pins, summed over all nets.
  Cheap to compute and it correlates well with routed length, which is why
  it is the standard placement proxy.
- **Moves** — shift a part, rotate it by 90°, or jump it somewhere else.
- **Acceptance** — a move that lowers cost is always taken; one that raises
  it is taken with probability `exp(-ΔC/T)`. The temperature `T` cools over
  the run, so the search wanders early and settles late.

Occupancy is **body-aware**: a component occupies its whole footprint
bounding box, not merely its pin holes. Without that, the optimiser would
happily tuck a resistor between a DIP's two pin rows — no pin there, but
the chip sits on it.

## Controlling it

```python
pb.autoplace(fixed=["J1", "SW1"], seed=0, epochs=80)
```

| Argument | Meaning |
|---|---|
| `fixed` | Components that must not move — connectors, panel controls, anything mechanically constrained |
| `seed` | Random seed. The run is fully deterministic, so the same seed gives the same board |
| `epochs` | Annealing epochs. More means longer and usually better |

Components inside a board `FIXED` zone never move, whether or not you name
them.

Fix anything whose position is decided by the outside world. A power
connector belongs at the board edge; a switch has to line up with a hole in
the enclosure. The optimiser has no way to know that.

## Watching it settle

Like the router, the placer is observable — it records a board snapshot per
epoch:

```python
pb.autoplace()
pb.export_story_video("settle.mp4")
```

The video shows the parts shuffling and settling, then the wires growing
between them. See {doc}`story`.

## Using it directly

```python
from kiedit.core.placer import PlaceNet, optimize_placement, hpwl

nets = [PlaceNet(name="GND", pins=[...], anchors=[(0, 0)])]
print(hpwl(nets))               # cost before
optimize_placement(project, nets, fixed={"J1"}, seed=0, epochs=80)
print(hpwl(nets))               # cost after
```

`PlaceNet` carries the movable `pins` and any fixed `anchors` — raw board
holes that pull the net towards a position without themselves moving.
