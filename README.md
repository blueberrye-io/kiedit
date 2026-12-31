# KiEdit

**Design circuits on perfboard, and let the computer do the tedious part.**

KiEdit is a Python tool for designing circuits on perfboard
(*Lochrasterplatine*) — the cheap prototyping boards with a bare grid of
holes and no pre-routed copper. You describe a circuit the way you think
about it, and KiEdit works out the wiring, checks it for mistakes, draws
it, and exports it to KiCad when you outgrow the perfboard.

```python
from kiedit.ui.notebook import Perfboard

pb = Perfboard(16, 20)
pb.place_lib("U1", (4, 6), "NE555")
pb.place("R1", (2, 9), (2, 13), "10k")
pb.place("D1", (12, 4), (12, 5), "red")

pb.connect("U1.VCC", "R1.1", net="VCC", color="red")
pb.connect("U1.OUT", "D1.1", net="out")

pb.autoroute()              # works out every wire
pb.check()                  # shorts, dangling pins, missing power
pb.export_svg("board.svg")
```

In a Jupyter notebook, a board renders itself — just evaluate `pb`.

## Why it is interesting

**Nets are emergent, not declared.** There is no separate netlist to keep in
sync. What is connected is whatever the copper says is connected,
reconstructed from the geometry by union-find over the holes. The rule
checker and the KiCad export both read from that one source of truth.

**The autorouter is a real one.** Perfboards route with *negotiated
congestion* (PathFinder): every net is ripped up and re-laid each pass,
overlaps are allowed but charged an escalating price, until the wiring is
conflict-free. Two layers, with component-side jumper wires where traces
must cross. Multi-pin nets grow as Steiner trees.

**Placement is optimised too.** Simulated annealing over the grid minimises
half-perimeter wirelength before routing — `pb.autoplace()` repositions the
parts and re-routes in one call.

**It is observable.** The router emits an event stream rather than just a
result, so a build replays step by step — as HTML slides, or as a video of
wires growing, backtracking and settling.

## Install

Needs **Python 3.13** or newer; KiEdit itself has no other dependencies.

```bash
python3.13 -m venv .venv
.venv/bin/pip install "kiedit[jupyter] @ git+https://github.com/blueberrye-io/kiedit.git"
.venv/bin/jupyter lab
```

The installation compiles the C core, which does the routing, rule checks and
placement much faster than Python. Without a C compiler it installs all the
same and computes in Python, with the same results. This tells you which one
is at work:

```bash
.venv/bin/python -c "from kiedit.core import native; print(native.enabled())"
```

Optional extras: `video` (PNG frames and videos of a build; video also needs
ffmpeg) and `jig` (3D-printable soldering jigs, Python 3.13 only, because
cadquery's OCCT backend has no 3.14 wheel yet).

To work on KiEdit itself:

```bash
git clone https://github.com/blueberrye-io/kiedit.git
cd kiedit
python3.13 -m venv .venv
.venv/bin/pip install -e ".[jupyter,video,jig,dev]"
make -C ccore               # after changes to the C sources (macOS)
.venv/bin/python -m pytest -q
```

## Documentation

```bash
.venv/bin/pip install -r docs/requirements.txt
cd docs && make html        # → docs/_build/html/index.html
```

- **Getting started** — install, first circuit, the whole loop
- **User guide** — boards, nets, routing, placement, rules, export, story
- **API reference** — generated from the docstrings
- **Theory** — how automatic routing works, from first principles, with
  sources; plus a walkthrough of every algorithm in the code

## What is in the box

```text
kiedit/
├── core/
│   ├── model/          Board, Component, Wire, Project
│   ├── library/        board definitions + component library
│   ├── router.py       autorouter — negotiated congestion, 2 layers, Steiner
│   ├── placer.py       placement optimiser — simulated annealing on HPWL
│   ├── netlist.py      geometric netlist — union-find over holes
│   ├── rules.py        ERC/DRC checker
│   ├── route_trace.py  observable event stream of a routing run
│   └── timeline.py     step-by-step replay for the story export
├── export/
│   ├── kicad/          .kicad_pcb / .kicad_sch / .kicad_pro
│   ├── story.py        HTML slides, PNG frames, video
│   └── jig3d.py        3D-printable soldering jigs (cadquery)
├── persistence/        .kiedit project format (JSON)
└── ui/
    ├── notebook.py     Perfboard / Breadboard — the design API
    └── svg_render.py   SVG rendering
```

`core/` and `export/` have **no UI dependencies**. That is deliberate: they
are the portable layers, destined for a Swift rewrite when KiEdit moves to
the iPad.

## Examples

Thirteen complete circuits live in `demo/JL/`, from a 555 blinker to a
CD4017 LED chaser:

```bash
.venv/bin/python demo/JL/11_led_chaser.py
```

## Breadboards

KiEdit also draws circuits on a solderless breadboard (*Steckbrett*) — handy
for build instructions, where the picture must match what goes into the
holes.

```python
from kiedit.ui.notebook import Breadboard

bb = Breadboard("half", rails=True)     # with + / − power rails
bb.place_ic("U1", 12, "LM324")          # DIP across the centre channel, pin 1 bottom left
bb.place("R1", "i6", "i13", "10k")
bb.wire("j15", "b+15", color="red")     # pin 4 (V+) to the bottom plus rail
bb.note("b+30", "+9 V", color="red")    # text flag next to a hole
bb.export_svg("versuch.svg")
```

Rows are addressed `a`–`j`; with `rails=True` the rails are `t+`, `t-` on top
and `b-`, `b+` at the bottom (`"t+5"` = top plus rail, column 5). Each rail
is one node along its whole length.

## Router tuning

The router's parameters were calibrated with a benchmark harness, which is
in the repo and takes your own circuits:

```bash
.venv/bin/python bench/route_bench.py            # baseline table
.venv/bin/python bench/route_bench.py --sweep    # grid search
```

## Status

Version 1.0: the notebook API (`Perfboard`, `Breadboard`) is meant to stay
compatible within 1.x; everything below it may still change. See
[CHANGELOG.md](CHANGELOG.md).

Developed and tested on macOS. On Linux and Windows it has not been tested.

There is no interactive GUI: you describe circuits in code and look at the
SVG. Jupyter is the comfortable place to do that, but nothing requires it.

## Licence

MIT — see [LICENSE](LICENSE).
