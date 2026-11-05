# Export

## KiCad

The graduation path. When a design outgrows perfboard, take it to a real
PCB:

```python
from kiedit.export.kicad import export_kicad_project

export_kicad_project(pb.project, "output/")
```

You get a directory with three files:

| File | Contents |
|---|---|
| `.kicad_pro` | Project file (JSON) |
| `.kicad_sch` | Schematic — component symbols and net labels |
| `.kicad_pcb` | PCB layout — real components, real nets, board outline |

Nets come from the physical netlist, so what KiCad receives is what your
copper actually says. The schematic's pin labels come from the same place.

:::{important}
The PCB export deliberately carries **no perfboard hole grid** — only the
real components and the nets between their pads. The grid is scaffolding
for building by hand; a PCB has no use for it, and exporting it would give
you a board full of meaningless holes to clean up.
:::

The export is gated on the rule checker:

```python
export_kicad_project(project, "out/")                 # raises on errors
export_kicad_project(project, "out/", strict=False)   # export anyway
```

Warnings never block. See {doc}`rules`.

## SVG

```python
pb.export_svg("board.svg")
```

A drawing of the board as it stands: holes, components with their bodies
and polarity markers, wires coloured by net, jumpers drawn over the base
layer with visible casing and via rings.

For the underlying renderer, with more control:

```python
from kiedit.ui.svg_render import render_board_svg

svg = render_board_svg(project, wire_colors=colors, show_nc=True)
```

`show_nc=True` rings every unconnected pin — grey for intentionally open,
red for dangling. A live checklist while building.

## 3D soldering jigs

A jig is a printed part that holds components in place while you solder,
so nothing shifts when you flip the board.

```python
pb.export_jig("jig.stl", mode="breadboard")
pb.export_jig("jig.step", mode="perfboard")
```

Both `.stl` (printing) and `.step` (CAD) come out. `breadboard` mode makes
a placement jig, `perfboard` mode a soldering jig.

This needs **cadquery**, which is the reason for the Python 3.13 pin. It is
the only optional-heavy dependency; everything else works without it.

## Saving a project

The native format is `.kiedit` — plain JSON holding the board definition,
the placed components, the wires, and the per-pin no-connect state.

```python
from kiedit.persistence.project_io import save_project, load_project

save_project(pb.project, "my_design.kiedit")
project = load_project("my_design.kiedit")
```

Being JSON, it diffs and version-controls sensibly.
