# Getting started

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

## Your first board

Create a perfboard 16 holes tall and 20 wide:

```python
from kiedit.ui.notebook import Perfboard

pb = Perfboard(16, 20)
```

### Addressing holes

Every hole has a `(row, col)` position, zero-based. You can also use
spreadsheet-style addresses, where the letter is the **row** and the number
is the **column**, both starting at one:

```python
(4, 6)      # row 4, column 6  — zero-based tuple
"e7"        # the same hole    — one-based address
```

Use whichever reads better. Anywhere KiEdit takes a position, it takes both.

### Placing components

Two-pin parts are placed by their two ends, so the part spans the holes you
give it:

```python
pb.place("R1", (2, 9), (2, 13), "10k")            # resistor, 4 holes long
pb.place("D1", (12, 4), (12, 5), "red")           # LED
pb.place("J1", (14, 0), (14, 2), "VCC/GND")       # power connector
```

Anything from the library — ICs, transistors, regulators — is placed by its
origin (pin 1) and looked up by name:

```python
pb.place_lib("U1", (4, 6), "NE555")
```

The reference designator prefix tells KiEdit what it is drawing: `R` is a
resistor, `C` a capacitor, `D` an LED, `U` an IC, and so on.

:::{tip}
Components may not overlap — and that includes the *body*, not just the
pins. The holes between a DIP's two pin rows carry no pin, but the chip
sits on them, so nothing else fits there.
:::

### Declaring connections

You do not draw wires by hand. You say what should be connected, and let
the router work out how:

```python
pb.connect("J1.1", "R1.1", "U1.VCC", "U1.RESET", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "D1.2", net="GND", color="black")
pb.connect("U1.OUT", "D1.1", net="out")
```

A pin is addressed as `Ref.pin`, where the pin part is either its **name**
(`U1.VCC`) or its **number** (`U1.8`). Raw holes work too, so you can
connect to a point on the board that has no component on it.

### Routing

```python
pb.autoroute()
```

That is the whole thing. The router lays copper for every net you declared,
crossing to component-side jumper wires where traces would otherwise
collide.

### Looking at it

In a Jupyter notebook, just evaluate the board and it draws itself:

```python
pb        # renders as SVG inline
```

Outside a notebook, write a file or print a summary:

```python
pb.export_svg("board.svg")
print(pb.info())
```

`info()` gives a text digest — useful in scripts and when something looks
wrong:

```text
Board: Generic 16x20 (2.54mm)
Grid:  16 × 20  (48.3 × 38.1 mm)
Components: 4
  U1     NE555           @ e7, f7, g7, h7, h10, g10, f10, e10
  R1     10k             @ c10, c14
  D1     red             @ m5, m6
  J1     VCC/GND         @ o1, o3
Wires: 6
  out    [blue  ] g7 → g6 → g5 → h5 → i5 → j5 → k5 → l5 → m5
  VCC    [red   ] e10 → d10 → c10
  ...
```

### Checking it

```python
for finding in pb.check():
    print(finding)
```

The checker reads the actual copper, so it catches what you built rather
than what you meant: shorts between different nets, a net that fell into
two disconnected islands, pins left dangling, IC power pins nobody wired.
An empty result means it found nothing to complain about.

## The whole thing

```python
from kiedit.ui.notebook import Perfboard

pb = Perfboard(16, 20)

pb.place_lib("U1", (4, 6), "NE555")
pb.place("R1", (2, 9), (2, 13), "10k")
pb.place("D1", (12, 4), (12, 5), "red")
pb.place("J1", (14, 0), (14, 2), "VCC/GND")

pb.connect("J1.1", "R1.1", "U1.VCC", "U1.RESET", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "D1.2", net="GND", color="black")
pb.connect("U1.OUT", "D1.1", net="out")

pb.autoroute()
pb.export_svg("board.svg")

for finding in pb.check():
    print(finding)
```

## Where to go next

- {doc}`guide/boards` — breadboards, custom boards, fixed zones
- {doc}`guide/routing` — how the autorouter decides, and how to steer it
- {doc}`guide/placement` — let KiEdit position the parts too
- {doc}`guide/export` — KiCad, SVG, 3D soldering jigs
- {doc}`guide/story` — export the build as slides or a video

The `demo/JL/` directory holds thirteen complete circuits, from a 555
blinker to a CD4017 LED chaser. Run one with:

```bash
.venv/bin/python demo/JL/11_led_chaser.py
```
