# KiEdit

**Design circuits on perfboard, and let the computer do the tedious part.**

KiEdit is a Python tool for designing circuits on perfboard
(*Lochrasterplatine*) — the cheap prototyping boards with a bare grid of
holes and no pre-routed copper. You describe a circuit the way you think
about it (place a part here, this pin connects to that one), and KiEdit
works out the wiring, checks it for mistakes, draws it, and exports it to
KiCad when you outgrow the perfboard.

```python
from kiedit.ui.notebook import Perfboard

pb = Perfboard(20, 28)
pb.place_lib("U1", (6, 10), "NE555")
pb.place("R1", (2, 13), (2, 17), "10k")
pb.place("D1", (14, 4), (14, 5), "red")

pb.connect("U1.VCC", "R1.1", net="VCC")
pb.connect("U1.OUT", "D1.1", net="out")

pb.autoroute()          # works out every wire
pb.check()              # flags shorts, dangling pins, missing power
pb.export_svg("board.svg")
```

In a Jupyter notebook, a board renders itself — just evaluate `pb`.

## What makes it different

**Nets are emergent, not declared.** There is no separate netlist file to
keep in sync. What is connected is whatever the copper says is connected,
reconstructed from the geometry. The rule checker and the KiCad export both
read from that single source of truth.

**The autorouter is a real one.** Perfboards route with *negotiated
congestion* (the PathFinder algorithm): every net is ripped up and re-laid
each pass, overlaps are allowed but charged an escalating price, until the
wiring is conflict-free. It routes over two layers, dropping to
component-side jumper wires where traces must cross.

**It is observable.** The router emits an event stream rather than just a
result, so a build can be replayed step by step — as HTML slides or as a
video of the wires growing, backtracking and settling.

## Where to start

:::{list-table}
:header-rows: 0
:widths: 30 70

* - {doc}`getting-started`
  - Install it and build your first circuit.
* - {doc}`guide/index`
  - The concepts, one at a time: boards, nets, routing, rules, export.
* - {doc}`api/index`
  - Every public class and function.
* - {doc}`theory/index`
  - How automatic routing actually works, from first principles.
:::

## Project status

KiEdit is an early-stage prototype under active development. The Python
implementation exists to get the data model and the algorithms right; the
core (`kiedit.core`, `kiedit.export`) is deliberately free of UI
dependencies so it can be ported to Swift for a future iPad app.

The API is **not yet stable** — expect it to change.

```{toctree}
:hidden:
:maxdepth: 2

getting-started
guide/index
api/index
theory/index
```
