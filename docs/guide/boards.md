# Boards

KiEdit models three kinds of board through one data structure. What differs
is which holes are already connected to each other before you start.

## Perfboard

A bare grid of holes with no copper between them. Nothing is connected
until you connect it.

```python
from kiedit.ui.notebook import Perfboard

pb = Perfboard(20, 30)              # 20 rows, 30 columns, 2.54 mm pitch
pb = Perfboard(20, 30, pitch=1.27)  # fine-pitch board
```

The two standard pitches are **2.54 mm** (100 mil — by far the most common)
and **1.27 mm** (50 mil).

## Breadboard

A solderless breadboard, where groups of holes are already tied together:
the `a`–`e` and `f`–`j` columns form five-hole strips, split by the centre
channel.

```python
from kiedit.ui.notebook import Breadboard

bb = Breadboard("half")     # 400 points, 30 columns
bb = Breadboard("full")     # 830 points, 63 columns
bb = Breadboard("mini")     # 170 points, 17 columns
```

Those pre-connected strips are real to KiEdit, not decoration: the router
knows two holes in the same strip are already connected and will not lay a
wire between them.

## Custom KiEdit boards

Boards with pre-routed areas are defined as JSON in
`kiedit/core/library/boards/` and loaded by name:

```python
from kiedit.core.library.boards import load_builtin_board

board = load_builtin_board("atmega328p_dev")
```

These carry **zones**:

- **`FIXED`** — pre-routed area with locked components. You cannot place
  anything here; the traces and parts are part of the board.
- **`FREE`** — ordinary perfboard. Place whatever you like.

This is the hardware side of the project: KiEdit-branded perfboards that
ship with the fiddly part (an MCU, its crystal, its decoupling) already
soldered and routed, leaving you the interesting half.

## Addressing

Every position is a `(row, col)` pair in grid units, zero-based. The
spreadsheet-style form is one-based, letter for the row and number for the
column:

```python
(0, 0)  == "a1"
(4, 6)  == "e7"
```

Both work everywhere a position is accepted.

To get from grid units to physical millimetres, ask the board:

```python
board.pad_mm(row, col)      # → (x_mm, y_mm)
```

## Going below the wrapper

`Perfboard` and `Breadboard` are thin conveniences. The model underneath is
plain data:

```python
from kiedit.core.model.board import Board
from kiedit.core.model.project import Project

board = Board.generic(rows=20, cols=30, pitch_mm=2.54)
project = Project(name="my design", board=board)
```

`pb.project` hands you that `Project` from a notebook board, which is what
the exporters, the rule checker and the netlist all consume.
