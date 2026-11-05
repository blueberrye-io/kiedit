"""Generate 3D-printable jigs for breadboard and perfboard assembly.

Two fundamentally different jig types:

**Breadboard jig (Anfänger-Hilfe) — implemented:**
    The jig sits ON TOP of the breadboard.  The user pushes component
    leads through the jig holes into the breadboard below.  Wire
    channels (grooves) on the top surface guide wire placement.
    Alignment pegs protrude downward into breadboard corner holes.
    No soldering required — purely a placement & wiring guide.

**Perfboard jig (Löt-Montagehilfe) — planned:**
    The jig sits BELOW, component-side up.  Components and wires are
    laid into the jig.  The perfboard is placed on top so leads poke
    through.  Flip the assembly and solder from the back.  Designed
    for small-batch production (build 10 identical boards).

Exports STEP (CAD interchange) and/or STL (3D printing).
"""

from __future__ import annotations

from pathlib import Path

import cadquery as cq

from kiedit.core.model.project import Project
from kiedit.core.model.component import Component
from kiedit.core.model.wire import Wire


# ── Shared jig parameters (mm) ──────────────────────────────────────

PLATE_THICKNESS = 2.5
LEAD_HOLE_DIA = 1.2          # Slightly larger than 1.0 mm component leads
BOARD_MARGIN = 2.0            # Extra plate margin around the board edges


# ── Breadboard jig parameters ───────────────────────────────────────

BB_GROOVE_WIDTH = 1.0         # Wire channel width
BB_GROOVE_DEPTH = 1.2         # Wire channel depth (wire sits flush)
BB_COMPONENT_CLEARANCE = 0.5  # Extra clearance around component body cutouts
BB_PEG_DIA = 1.8              # Alignment peg diameter (fits in 1.0 mm holes snugly)
BB_PEG_HEIGHT = 4.0           # Peg length protruding downward into breadboard
BB_LABEL_DEPTH = 0.4          # Engraved text depth for ref designators


# ── Breadboard jig ──────────────────────────────────────────────────


def generate_breadboard_jig(project: Project) -> cq.Workplane:
    """Generate a 3D breadboard placement jig.

    The jig sits on top of the breadboard:
    - Alignment pegs on the bottom (protrude into breadboard corner holes)
    - Through-holes at every pad position (component leads pass through)
    - Component body cutouts on top surface (recessed, with thin floor)
    - Wire grooves on top surface
    """
    board = project.board
    pitch = board.pitch_mm
    margin = BOARD_MARGIN

    # Physical board extent
    bw = board.width_mm
    bh = board.height_mm

    # Plate dimensions (with margin)
    pw = bw + 2 * margin
    ph = bh + 2 * margin

    # ── Base plate ───────────────────────────────────────────────
    jig = (
        cq.Workplane("XY")
        .box(pw, ph, PLATE_THICKNESS, centered=False)
        .translate((-margin, -margin, 0))
    )

    # ── Lead holes at all pad positions ──────────────────────────
    pad_positions = []
    for r in range(board.rows):
        for c in range(board.cols):
            x, y = board.pad_mm(r, c)
            pad_positions.append((x, y))

    if pad_positions:
        jig = (
            jig.faces(">Z").workplane()
            .pushPoints(pad_positions)
            .hole(LEAD_HOLE_DIA)
        )

    # ── Component body cutouts (top surface) ─────────────────────
    for comp in project.components:
        jig = _bb_cut_component(jig, comp, board)

    # ── Wire grooves (top surface) ───────────────────────────────
    for wire in project.wires:
        jig = _bb_cut_wire_groove(jig, wire, board)

    # ── Alignment pegs (bottom, protrude downward) ───────────────
    corners = [
        board.pad_mm(0, 0),
        board.pad_mm(0, board.cols - 1),
        board.pad_mm(board.rows - 1, 0),
        board.pad_mm(board.rows - 1, board.cols - 1),
    ]
    for cx, cy in corners:
        peg = (
            cq.Workplane("XY")
            .cylinder(BB_PEG_HEIGHT, BB_PEG_DIA / 2,
                      centered=(True, True, False))
            .translate((cx, cy, -BB_PEG_HEIGHT))
        )
        jig = jig.union(peg)

    return jig


def _bb_cut_component(jig: cq.Workplane, comp: Component,
                       board) -> cq.Workplane:
    """Cut a rectangular recess for a component body on the top surface.

    Leaves a thin floor (0.5 mm) so the jig stays in one piece.
    """
    positions = comp.pin_positions()
    if not positions:
        return jig

    xs = []
    ys = []
    for _, r, c in positions:
        x, y = board.pad_mm(r, c)
        xs.append(x)
        ys.append(y)

    cl = BB_COMPONENT_CLEARANCE
    x_lo = min(xs) - cl
    x_hi = max(xs) + cl
    y_lo = min(ys) - cl
    y_hi = max(ys) + cl

    w = x_hi - x_lo
    h = y_hi - y_lo
    cx = (x_lo + x_hi) / 2
    cy = (y_lo + y_hi) / 2

    # Cut from top, leave 0.5 mm floor
    floor = 0.5
    cut_depth = PLATE_THICKNESS - floor

    cutout = (
        cq.Workplane("XY")
        .box(w, h, cut_depth, centered=(True, True, False))
        .translate((cx, cy, floor))
    )
    return jig.cut(cutout)


def _bb_cut_wire_groove(jig: cq.Workplane, wire: Wire,
                         board) -> cq.Workplane:
    """Cut a wire groove along a wire path on the top surface."""
    if len(wire.path) < 2:
        return jig

    import math

    for i in range(len(wire.path) - 1):
        r1, c1 = wire.path[i]
        r2, c2 = wire.path[i + 1]
        x1, y1 = board.pad_mm(r1, c1)
        x2, y2 = board.pad_mm(r2, c2)

        dx = x2 - x1
        dy = y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        if length < 0.01:
            continue

        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        angle = math.degrees(math.atan2(dy, dx))

        groove = (
            cq.Workplane("XY")
            .box(length + BB_GROOVE_WIDTH, BB_GROOVE_WIDTH, BB_GROOVE_DEPTH,
                 centered=(True, True, False))
            .translate((cx, cy, PLATE_THICKNESS - BB_GROOVE_DEPTH))
            .rotate((cx, cy, 0), (cx, cy, 1), angle)
        )
        jig = jig.cut(groove)

    return jig


# ── Perfboard jig (future) ──────────────────────────────────────────


def generate_perfboard_jig(project: Project) -> cq.Workplane:
    """Generate a perfboard soldering jig.

    NOT YET IMPLEMENTED.  This will be the production/soldering jig:
    components and wires are placed into the jig face-up, the perfboard
    is laid on top, and the assembly is flipped for soldering.
    """
    raise NotImplementedError(
        "Perfboard soldering jig is planned but not yet implemented. "
        "Use generate_breadboard_jig() for the breadboard placement jig."
    )


# ── Export helpers ───────────────────────────────────────────────────


def export_jig(project: Project, path: str | Path,
               mode: str = "breadboard") -> Path:
    """Generate and export a jig.

    Args:
        project: The KiEdit project
        path: Output file path (.step or .stl)
        mode: "breadboard" (placement jig) or "perfboard" (soldering jig)

    Returns:
        The output path.
    """
    path = Path(path)

    if mode == "breadboard":
        jig = generate_breadboard_jig(project)
    elif mode == "perfboard":
        jig = generate_perfboard_jig(project)
    else:
        raise ValueError(f"Unknown jig mode '{mode}'. Use 'breadboard' or 'perfboard'.")

    if path.suffix.lower() in (".step", ".stp"):
        cq.exporters.export(jig, str(path), exportType="STEP")
    elif path.suffix.lower() == ".stl":
        cq.exporters.export(jig, str(path), exportType="STL")
    else:
        raise ValueError(f"Unsupported format: {path.suffix}. Use .step or .stl")

    return path


def export_jig_set(project: Project, output_dir: str | Path,
                   mode: str = "breadboard") -> dict[str, Path]:
    """Export both STEP and STL versions of a jig."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if mode == "breadboard":
        jig = generate_breadboard_jig(project)
    elif mode == "perfboard":
        jig = generate_perfboard_jig(project)
    else:
        raise ValueError(f"Unknown jig mode '{mode}'. Use 'breadboard' or 'perfboard'.")

    stem = f"{project.name}_jig_{mode}"
    paths = {}

    step_path = output_dir / f"{stem}.step"
    cq.exporters.export(jig, str(step_path), exportType="STEP")
    paths["step"] = step_path

    stl_path = output_dir / f"{stem}.stl"
    cq.exporters.export(jig, str(stl_path), exportType="STL")
    paths["stl"] = stl_path

    return paths
