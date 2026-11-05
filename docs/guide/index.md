# User guide

The concepts behind KiEdit, one at a time. Each page stands on its own —
read them in order for a tour, or jump to the one you need.

```{toctree}
:maxdepth: 2

boards
nets
routing
placement
rules
export
story
```

## The shape of the thing

KiEdit is built in layers, and it helps to know which one you are talking
to:

```text
        ui/notebook.py         Perfboard / Breadboard — what you write
             │
   ┌─────────┴──────────┐
   │                    │
core/                export/
  model/   the data     kicad/    .kicad_pcb / .kicad_sch / .kicad_pro
  router   the wiring   story     slides, PNG frames, video
  placer   the layout   jig3d     3D-printable soldering jigs
  netlist  what's connected
  rules    what's wrong
```

`core/` and `export/` have **no UI dependencies at all**. That is
deliberate: they are the portable layers, and they will be rewritten in
Swift when KiEdit moves to the iPad. The notebook wrapper is a convenience
shell over them — anything you can do through `Perfboard` you can do
against the model directly.
