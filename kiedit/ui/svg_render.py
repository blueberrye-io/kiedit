"""SVG rendering for KiEdit board visualisation.

Produces an inline SVG string showing the board grid, placed components,
and wires.  No external dependencies — pure string building.
"""

from __future__ import annotations

from kiedit.core.model.project import Project

# ── Layout constants (pixels) ────────────────────────────────────────

GRID_PX = 22            # Distance between adjacent pads
PAD_R = 3.0             # Pad circle radius
MARGIN_L = 35           # Left margin (row labels)
MARGIN_T = 28           # Top margin (column labels)
MARGIN_R = 12
MARGIN_B = 12
GAP_PX = 26             # Extra pixels for DIP channel

COMP_PAD = 7            # Half-height of component body above/below grid line

# ── Colour palette ───────────────────────────────────────────────────

BG = "#fafaf6"
BOARD_BG = "#f5f0e8"
GAP_BG = "#ebe4d4"
PAD_CLR = "#9e9e9e"
PAD_USED = "#424242"
LABEL_CLR = "#888"

COMP_STYLES: dict[str, tuple[str, str]] = {
    # prefix → (fill, stroke)
    "R": ("#d4a574", "#8d6e63"),
    "C": ("#ffd54f", "#f9a825"),
    "D": ("#66bb6a", "#388e3c"),
    "U": ("#546e7a", "#263238"),
    "L": ("#7986cb", "#3949ab"),
    "Q": ("#4dd0e1", "#00838f"),
    "J": ("#a1887f", "#6d4c41"),
    "V": ("#ef5350", "#c62828"),
}
COMP_DEFAULT = ("#90a4ae", "#546e7a")

WIRE_PALETTE: dict[str, str] = {
    "red": "#e53935",
    "blue": "#1e88e5",
    "green": "#43a047",
    "yellow": "#fdd835",
    "orange": "#fb8c00",
    "black": "#333",
    "white": "#e0e0e0",
    "purple": "#8e24aa",
    "brown": "#795548",
    "gray": "#9e9e9e",
}

# No-connect markers on component pins (mirror the rule checker):
RAIL_PLUS = "#e53935"      # power rail lines
RAIL_MINUS = "#1e88e5"
NC_OPEN = "#bbbbbb"        # unconnected and intentional (pin in no_connect)
NC_DANGLING = "#e53935"    # unconnected but expected connected (an error)

ROW_LABELS = list("abcdefghij")


# ── Public API ───────────────────────────────────────────────────────


def render_board_svg(
    project: Project,
    wire_colors: list[str] | None = None,
    col_start: int = 1,
    title: str | None = None,
    show_nc: bool = True,
    notes: list[tuple[int, int, str, str]] | None = None,
    rail_colors: dict[int, str] | None = None,
    realistic: bool = False,
    cols: tuple[int, int] | None = None,
) -> str:
    """Render the current project state as an SVG string.

    Args:
        project:     The KiEdit project to render.
        wire_colors: Colour name (or hex) for each wire, by list index.
        col_start:   First column label number (1 = 1-based display).
        title:       Optional title shown above the board.
        show_nc:     Ring every unconnected component pin (grey = intentional
                     open, red = dangling); the marker clears once the pin is
                     wired.  A live checklist that mirrors the rule checker.
        notes:       ``(row, col, text, colour)`` flags drawn next to holes,
                     e.g. "+9 V" at a rail end — display only.
        rail_colors: Override the line colour of a rail row (name or hex).
        realistic:   Draw resistors, LEDs, diodes, transistors, buttons and
                     capacitors as top-view part drawings (see parts_draw);
                     anything else keeps the coloured-bar body.
        cols:        First and last column to draw (0-based); default all.
                     Parts and wires outside the range are not clipped, so
                     choose it to cover the circuit.

    Returns:
        A complete ``<svg>…</svg>`` string.
    """
    board = project.board
    has_gap = board.gap_after_row is not None
    gap = GAP_PX if has_gap else 0
    px_per_mm = GRID_PX / board.pitch_mm

    def extra_px(row: int) -> float:
        """Vertical offset of a row from all gaps above it, in pixels."""
        e = gap if has_gap and row > board.gap_after_row else 0
        for after, mm in board.extra_gaps.items():
            if row > after:
                e += mm * px_per_mm
        return e

    # Canvas size
    c_first, c_last = cols or (0, board.cols - 1)
    gw = (c_last - c_first) * GRID_PX
    gh = (board.rows - 1) * GRID_PX + extra_px(board.rows - 1)
    title_h = 22 if title else 0
    svg_w = MARGIN_L + gw + MARGIN_R
    svg_h = MARGIN_T + gh + MARGIN_B + title_h

    used = project.used_pads()

    # Grid-coord → SVG-coord helper
    def g(row: int, col: int) -> tuple[float, float]:
        x = MARGIN_L + (col - c_first) * GRID_PX
        y = MARGIN_T + title_h + row * GRID_PX + extra_px(row)
        return x, y

    o: list[str] = []  # output lines
    _a = o.append

    # ── SVG open ─────────────────────────────────────────────────
    _a(f'<svg xmlns="http://www.w3.org/2000/svg" '
       f'width="{svg_w}" height="{svg_h}" '
       f'viewBox="0 0 {svg_w} {svg_h}" '
       f'style="font-family:Menlo,Consolas,monospace">')

    # Background
    _a(f'<rect width="{svg_w}" height="{svg_h}" fill="{BG}"/>')

    # Board area
    bx, by = MARGIN_L - 10, MARGIN_T + title_h - 10
    _a(f'<rect x="{bx}" y="{by}" width="{gw+20}" height="{gh+20}" '
       f'rx="5" fill="{BOARD_BG}"/>')

    # DIP gap stripe
    if has_gap:
        gy = g(board.gap_after_row, 0)[1] + GRID_PX * 0.45
        _a(f'<rect x="{bx}" y="{gy}" width="{gw+20}" height="{gap + GRID_PX*0.1}" '
           f'rx="2" fill="{GAP_BG}"/>')

    # Title
    if title:
        _a(f'<text x="{svg_w/2}" y="16" text-anchor="middle" '
           f'font-size="12" font-weight="bold" fill="#555">{_esc(title)}</text>')

    # ── Power rails: red line beside "+", blue beside "−" ────────
    for r in board.bus_rows:
        _, y = g(r, 0)
        lbl = board.row_label(r)
        plus = lbl.endswith("+")
        top = has_gap and r < board.gap_after_row
        # outer rail on the board edge: + outside on top, + outside at bottom
        side = (-1 if plus else 1) if top else (1 if plus else -1)
        ly = y + side * GRID_PX * 0.42
        clr = RAIL_PLUS if plus else RAIL_MINUS
        if rail_colors and r in rail_colors:
            clr = WIRE_PALETTE.get(rail_colors[r], rail_colors[r])
        _a(f'<line x1="{bx+4}" y1="{ly}" x2="{bx+gw+16}" y2="{ly}" '
           f'stroke="{clr}" stroke-width="1.6"/>')

    # ── Labels ───────────────────────────────────────────────────
    for r in range(board.rows):
        _, y = g(r, c_first)
        lbl = board.row_label(r)
        clr = LABEL_CLR
        if r in board.bus_rows:
            clr = RAIL_PLUS if lbl.endswith("+") else RAIL_MINUS
            if rail_colors and r in rail_colors:
                clr = WIRE_PALETTE.get(rail_colors[r], rail_colors[r])
            lbl = "+" if lbl.endswith("+") else "\u2212"
        elif board.row_labels is None:
            lbl = ROW_LABELS[r] if r < len(ROW_LABELS) else str(r)
        _a(f'<text x="{MARGIN_L-16}" y="{y+4}" text-anchor="middle" '
           f'font-size="11" fill="{clr}">{_esc(lbl)}</text>')

    for c in range(c_first, c_last + 1):
        num = c + col_start
        if c in (c_first, c_last) or num % 5 == 0:
            x, _ = g(0, c)
            _a(f'<text x="{x}" y="{MARGIN_T + title_h - 12}" text-anchor="middle" '
               f'font-size="9" fill="{LABEL_CLR}">{num}</text>')

    # ── Pads ─────────────────────────────────────────────────────
    for r in range(board.rows):
        for c in range(c_first, c_last + 1):
            x, y = g(r, c)
            clr = PAD_USED if (r, c) in used else PAD_CLR
            _a(f'<circle cx="{x}" cy="{y}" r="{PAD_R}" fill="{clr}"/>')

    # ── Wires (below components) ─────────────────────────────────
    # Two layers: base copper (B.Cu) lies flat on the board; jumpers
    # (F.Cu) are physical wire bridges on the component side, sitting
    # *above* it.  Draw the base layer first, then jumpers on top with a
    # background-coloured casing so they visibly bridge over a crossing
    # instead of looking like a short.
    wc = wire_colors or []

    def _pts(wire) -> str:
        return " ".join(f"{g(r, c)[0]},{g(r, c)[1]}" for r, c in wire.path)

    def _colour(i: int) -> str:
        name = wc[i] if i < len(wc) else "blue"
        return WIRE_PALETTE.get(name, name)   # unknown name = raw hex/css

    indexed = [(i, w) for i, w in enumerate(project.wires) if len(w.path) >= 2]
    # Only distinguish layers when the board is genuinely two-layer routed.
    # Manual wires and breadboard jumpers don't set a layer (they default to
    # F.Cu) and live on one plane, so render them all as plain base traces.
    two_layer = len({w.layer for _, w in indexed}) >= 2
    base = [(i, w) for i, w in indexed if not two_layer or w.layer == "B.Cu"]
    jumpers = [(i, w) for i, w in indexed if two_layer and w.layer != "B.Cu"]

    # Base copper: solid trace + soft endpoint dots.
    for i, wire in base:
        colour = _colour(i)
        _a(f'<polyline points="{_pts(wire)}" fill="none" '
           f'stroke="{colour}" stroke-width="2.5" '
           f'stroke-linecap="round" stroke-linejoin="round"/>')
        for idx in (0, -1):
            x, y = g(*wire.path[idx])
            _a(f'<circle cx="{x}" cy="{y}" r="4" fill="{colour}" opacity=".45"/>')

    # Jumper casings first (all of them), so a jumper bridges over any
    # base trace it crosses — but two jumpers sharing this layer still
    # read as joined (they can't physically cross on one side).
    for _, wire in jumpers:
        _a(f'<polyline points="{_pts(wire)}" fill="none" '
           f'stroke="{BOARD_BG}" stroke-width="6" '
           f'stroke-linecap="round" stroke-linejoin="round"/>')

    # Jumper conductors on top, with hollow via-style endpoint rings.
    for i, wire in jumpers:
        colour = _colour(i)
        _a(f'<polyline points="{_pts(wire)}" fill="none" '
           f'stroke="{colour}" stroke-width="2.5" '
           f'stroke-linecap="round" stroke-linejoin="round"/>')
        for idx in (0, -1):
            x, y = g(*wire.path[idx])
            _a(f'<circle cx="{x}" cy="{y}" r="4" fill="{BG}" '
               f'stroke="{colour}" stroke-width="1.5"/>')

    # ── Components ───────────────────────────────────────────────
    for comp in project.components:
        if realistic and _draw_realistic_comp(o, comp, g):
            continue
        _draw_component(o, comp, project.board, g)

    # ── Notes: text flags next to holes ──────────────────────────
    for r, c, text, clr in notes or []:
        x, y = g(r, c)
        _a(f'<circle cx="{x}" cy="{y}" r="4.5" fill="none" stroke="{clr}" stroke-width="1.5"/>')
        # near the right edge the flag points left, so it stays on the canvas
        right = c > c_last - 5
        tx, anchor = (x - 7, "end") if right else (x + 7, "start")
        # a pale plate behind the text, so rail lines don't strike it through
        tw = len(text) * 6.4 + 4
        px0 = tx - tw if right else tx - 2
        _a(f'<rect x="{px0:.1f}" y="{y-16}" width="{tw:.1f}" height="13" rx="2" '
           f'fill="{BG}" opacity=".92"/>')
        _a(f'<text x="{tx}" y="{y-6}" text-anchor="{anchor}" font-size="10" '
           f'font-weight="bold" fill="{clr}">{_esc(text)}</text>')

    # ── No-connect markers (on top, so they stay visible) ────────
    if show_nc:
        nl = project.netlist()
        for comp in project.components:
            nc = comp.no_connect or set()
            for pin_name, r, c in comp.pin_positions():
                if nl.is_pin_connected(comp.ref, pin_name):
                    continue
                if _joined_inside(comp, pin_name, nl):
                    continue
                x, y = g(r, c)
                colour = NC_OPEN if pin_name in nc else NC_DANGLING
                _a(f'<circle cx="{x}" cy="{y}" r="4.5" fill="none" '
                   f'stroke="{colour}" stroke-width="1.5"/>')

    _a("</svg>")
    return "\n".join(o)


# ── Internal helpers ─────────────────────────────────────────────────


def _draw_component(o: list[str], comp, board, g):
    """Append SVG elements for one component."""
    prefix = "".join(ch for ch in comp.ref if ch.isalpha())
    fill, stroke = COMP_STYLES.get(prefix, COMP_DEFAULT)

    positions = comp.pin_positions()
    if not positions:
        return

    scoords = [(name, *g(r, c)) for name, r, c in positions]
    xs = [x for _, x, _ in scoords]
    ys = [y for _, _, y in scoords]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)

    # Body rectangle
    p = COMP_PAD
    rx, ry = x0 - p, y0 - p
    rw, rh = x1 - x0 + 2 * p, y1 - y0 + 2 * p
    o.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" '
             f'rx="3" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')

    # Pin dots
    for _, px, py in scoords:
        o.append(f'<circle cx="{px}" cy="{py}" r="2" fill="white" opacity=".7"/>')

    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    # DIP across a breadboard channel: notch on the pin-1 end, dot at pin 1
    if getattr(comp.comp_def, "body", "") == "dip":
        pin1 = next(((px, py) for name, px, py in scoords
                     if comp.comp_def.pin_by_name(name)
                     and comp.comp_def.pin_by_name(name).pin_number == "1"), None)
        left = pin1 is None or pin1[0] <= cx      # notch on the pin-1 end
        ex = rx if left else rx + rw
        sweep = 1 if left else 0
        o.append(f'<path d="M{ex},{cy-5} A5,5 0 0 {sweep} {ex},{cy+5}" '
                 f'fill="{GAP_BG}" stroke="{stroke}" stroke-width="1.2"/>')
        if pin1:
            dx = 5 if left else -5
            dy = -6 if pin1[1] > cy else 6
            o.append(f'<circle cx="{pin1[0]+dx}" cy="{pin1[1]+dy}" r="1.8" fill="white"/>')

    # Polarity marker: "+" next to a pin named "+"
    plus = next(((px, py) for name, px, py in scoords if name == "+"), None)
    if plus:
        ppx, ppy = plus
        mx = ppx + (6 if cx > ppx else -6 if cx < ppx else 0)
        my = ppy + (6 if cy > ppy else -6 if cy < ppy else 0)
        o.append(f'<text x="{mx}" y="{my+4}" text-anchor="middle" '
                 f'font-size="12" font-weight="bold" fill="white">+</text>')

    # Label: if "ref value" fits inside the body render it inside;
    # otherwise put the ref inside and the full label beside the body.
    horizontal = rw >= rh
    avail = (rw if horizontal else rh) - 4
    full = f"{comp.ref}  {comp.value}" if comp.value else comp.ref
    if len(full) * 6.5 <= avail:
        label, beside = full, None
    else:
        label, beside = comp.ref, f"{comp.ref} {comp.value}"
    label = _esc(label)

    if horizontal:
        o.append(f'<text x="{cx}" y="{cy+3.5}" text-anchor="middle" '
                 f'font-size="9" font-weight="bold" fill="white">{label}</text>')
    else:
        o.append(f'<text x="{cx}" y="{cy+3.5}" text-anchor="middle" '
                 f'font-size="9" font-weight="bold" fill="white" '
                 f'transform="rotate(-90 {cx} {cy})">{label}</text>')

    # Descriptive label beside the body when it doesn't fit inside
    if beside:
        btext = _esc(beside)
        if horizontal:
            o.append(f'<text x="{cx}" y="{ry-3}" text-anchor="middle" '
                     f'font-size="8.5" fill="#555">{btext}</text>')
        else:
            o.append(f'<text x="{rx+rw+4}" y="{cy+3}" text-anchor="start" '
                     f'font-size="8.5" fill="#555">{btext}</text>')


def _joined_inside(comp, pin_name: str, nl) -> bool:
    """A free leg of the four-legged tactile switch is not open when its twin (1/1b, 2/2b) is
    wired: the two are one piece of metal. Such a leg gets no no-connect ring."""
    if comp.comp_def.name != "Pushbutton_4":
        return False
    twin = pin_name[:-1] if pin_name.endswith("b") else pin_name + "b"
    return nl.is_pin_connected(comp.ref, twin)


def _draw_realistic_comp(o: list[str], comp, g) -> bool:
    """Realistic part drawing plus a small label above it."""
    from kiedit.ui.parts_draw import carries_label, draw_realistic
    positions = comp.pin_positions()
    if not positions:
        return False
    pts = [g(r, c) for _, r, c in positions]
    extent = draw_realistic(o, comp, pts)
    if extent is False:
        return False
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    label = f"{comp.ref} {comp.value}" if comp.value else comp.ref
    lx, ly = (min(xs) + max(xs)) / 2, min(ys) - float(extent) - 4
    if carries_label(comp) and min(ys) == max(ys) and len(label) <= 11:
        # on the body, so the holes behind the part stay visible
        o.append(f'<text x="{lx:.1f}" y="{ys[0] - 3.5:.1f}" text-anchor="middle" '
                 f'font-size="7.5" fill="#fff">{_esc(label)}</text>')
        return True
    tw = len(label) * 5.3 + 6
    o.append(f'<rect x="{lx - tw / 2:.1f}" y="{ly - 9:.1f}" width="{tw:.1f}" height="12" '
             f'rx="2" fill="{BG}" opacity=".9"/>')
    o.append(f'<text x="{lx:.1f}" y="{ly:.1f}" '
             f'text-anchor="middle" font-size="8.5" fill="#555">{_esc(label)}</text>')
    return True


def _esc(text: str) -> str:
    """Minimal XML escaping."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
