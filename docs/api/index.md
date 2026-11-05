# API reference

Generated from the docstrings in the source.

The package splits into four groups, and the boundary between them is
architectural rather than cosmetic: **`core` and `export` have no UI
dependencies**, because they are the layers destined to be rewritten in
Swift for the iPad app.

```{toctree}
:maxdepth: 2

ui
model
core
export
```

## Quick map

| I want to… | Look at |
|---|---|
| Design a board interactively | {mod}`kiedit.ui.notebook` |
| Work with the data model directly | {mod}`kiedit.core.model.project` |
| Route, or tune the router | {mod}`kiedit.core.router` |
| Optimise placement | {mod}`kiedit.core.placer` |
| Find out what is connected | {mod}`kiedit.core.netlist` |
| Check a design for mistakes | {mod}`kiedit.core.rules` |
| Export to KiCad | {mod}`kiedit.export.kicad` |
| Build slides or a video | {mod}`kiedit.core.timeline`, {mod}`kiedit.export.story` |
| Save and load | {mod}`kiedit.persistence.project_io` |
