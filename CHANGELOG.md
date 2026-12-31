# Changelog

## 1.0.0 (2026-12-31)

First release.

- **Perfboard and breadboard** in one API, made for Jupyter: a board draws
  itself as SVG.
- **Autorouter:** negotiated congestion on two layers for perfboards, jumper
  wires between strips for breadboards with power rails.
- **Placement** by simulated annealing (`autoplace`).
- **Rule check** (`check`) on the netlist read back from the copper.
- **C core** for routing, netlist, rules and placement, compiled during
  installation; Python takes over where it is missing, with the same results.
- **Export:** SVG, KiCad (board, schematic, project), step-by-step slides and
  video, 3D-printable soldering jigs.
- **Realistic part drawings** and 13 worked breadboard experiments in
  `demo/experimentierset/`.
