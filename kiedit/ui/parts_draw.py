"""Realistic top-view drawings of common through-hole parts.

Used by :func:`kiedit.ui.svg_render.render_board_svg` when ``realistic=True``
(the default stays the compact coloured-bar style).  Each drawer gets the
component and the pin coordinates in SVG pixels and appends SVG elements.
A drawer returns ``False`` when it cannot handle the part, so the caller
falls back to the plain body.

Covered: resistors (colour bands from the value), LEDs (coloured dome,
flat cathode side), diodes (body with cathode band), TO-92 transistors
(D-shaped body), phototransistors in an LED case (flat side = pin 2), trimmer
potentiometers, piezo discs, tactile push buttons (two or four legs), ceramic and electrolytic capacitors.
"""

from __future__ import annotations

import math
import re

LEAD = "#a7a7a0"
LEAD_W = 1.6

# ── Resistor colour code ─────────────────────────────────────────────

BAND = ["#222", "#7a4a12", "#d32f2f", "#f57c00", "#fbc02d",
        "#388e3c", "#1565c0", "#7b1fa2", "#9e9e9e", "#fafafa"]
GOLD = "#c9a227"


def _ohms(value: str) -> float | None:
    """Parse "470", "4k7", "10k", "1M", "2.2k", "470 Ω" into ohms."""
    v = value.strip().replace("Ω", "").replace("ohm", "").replace(" ", "")
    v = v.replace(",", ".")
    m = re.fullmatch(r"(\d+)([kKmMrR])(\d+)", v)          # 4k7, 1M5, 4R7
    if m:
        mult = {"k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6, "r": 1, "R": 1}[m.group(2)]
        return float(f"{m.group(1)}.{m.group(3)}") * mult
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kKmM]?)", v)
    if not m:
        return None
    mult = {"": 1, "k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6}[m.group(2)]
    return float(m.group(1)) * mult


def resistor_bands(value: str) -> list[str] | None:
    """Four-band colour code (two digits, multiplier, gold) or None."""
    r = _ohms(value)
    if not r or r < 1:
        return None
    exp = int(math.floor(math.log10(r))) - 1
    digits = round(r / 10 ** exp)
    if digits >= 100:                      # rounding 99.6 -> 100
        digits //= 10
        exp += 1
    d1, d2 = divmod(digits, 10)
    if not (0 <= exp <= 9):
        return None
    return [BAND[d1], BAND[d2], BAND[exp], GOLD]


# ── LED colours ──────────────────────────────────────────────────────

LED_COLOURS = {
    "rot": "#e53935", "red": "#e53935",
    "grün": "#43a047", "gruen": "#43a047", "green": "#43a047",
    "gelb": "#fdd835", "yellow": "#fdd835",
    "blau": "#1e88e5", "blue": "#1e88e5",
    "weiß": "#f5f5f5", "weiss": "#f5f5f5", "white": "#f5f5f5",
    "orange": "#fb8c00",
}


def _led_colour(comp) -> str | None:
    text = f"{comp.value} {comp.comp_def.name}".lower()
    for word, colour in LED_COLOURS.items():
        if word in text:
            return colour
    # place() calls every D part "LED/Diode"; that alone does not make it an LED
    if "led" in text.replace("led/diode", ""):
        return LED_COLOURS["rot"]
    return None


# ── Geometry helper ──────────────────────────────────────────────────


def _axis(points):
    """Centre, length and angle (deg) of the line through first/last pin."""
    (x0, y0), (x1, y1) = points[0], points[-1]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    length = math.hypot(x1 - x0, y1 - y0)
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
    return cx, cy, length, angle


def _leads(o, points, cx, cy, half_body, angle):
    """Grey leads from each end pin to the body edge along the axis."""
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    (x0, y0), (x1, y1) = points[0], points[-1]
    o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{cx - ux * half_body:.1f}" '
             f'y2="{cy - uy * half_body:.1f}" stroke="{LEAD}" stroke-width="{LEAD_W}"/>')
    o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{cx + ux * half_body:.1f}" '
             f'y2="{cy + uy * half_body:.1f}" stroke="{LEAD}" stroke-width="{LEAD_W}"/>')


def _pin_dots(o, points):
    for x, y in points:
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="{LEAD}"/>')


# ── Drawers ──────────────────────────────────────────────────────────


def _resistor(o, comp, pts) -> float | bool:
    if len(pts) != 2:
        return False
    cx, cy, length, ang = _axis(pts)
    body = min(max(length - 10, 18), 34)
    _leads(o, pts, cx, cy, body / 2, ang)
    _pin_dots(o, pts)
    g = [f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">',
         f'<rect x="{-body / 2:.1f}" y="-5" width="{body:.1f}" height="10" rx="4.5" '
         f'fill="#e8d3a9" stroke="#b39461" stroke-width="1"/>']
    bands = resistor_bands(comp.value or "")
    if bands:
        step = body / 6.0
        for i, colour in enumerate(bands):
            bx = -body / 2 + step * (1 + i) if i < 3 else body / 2 - step
            g.append(f'<rect x="{bx - 1.4:.1f}" y="-5" width="2.8" height="10" fill="{colour}"/>')
    g.append("</g>")
    o.extend(g)
    return 5.0


def _led(o, comp, pts, colour) -> float | bool:
    if len(pts) != 2:
        return False
    cx, cy, length, ang = _axis(pts)
    _leads(o, pts, cx, cy, 7, ang)
    _pin_dots(o, pts)
    # anode is pin 1 ("A" or "+"), the flat side of the rim marks the cathode
    o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
             f'<path d="M5.5,-8.2 A9,9 0 1 0 5.5,8.2 Z" fill="{colour}" opacity=".35"/>'
             f'<circle r="6.8" fill="{colour}" stroke="#00000055" stroke-width="1"/>'
             f'<circle cx="-2.2" cy="-2.4" r="2" fill="#ffffff" opacity=".65"/>'
             f'</g>')
    return 9.0


def _diode(o, comp, pts) -> float | bool:
    if len(pts) != 2:
        return False
    cx, cy, length, ang = _axis(pts)
    body = min(max(length - 10, 16), 26)
    _leads(o, pts, cx, cy, body / 2, ang)
    _pin_dots(o, pts)
    # cathode = pin 2 (K / "-"): band on the +x end of the rotated frame
    o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
             f'<rect x="{-body / 2:.1f}" y="-4.5" width="{body:.1f}" height="9" rx="2" fill="#2b2b2b"/>'
             f'<rect x="{body / 2 - 5:.1f}" y="-4.5" width="3" height="9" fill="#d9d9d9"/>'
             f'</g>')
    return 4.5


def _to92(o, comp, pts, value) -> float | bool:
    if len(pts) != 3:
        return False
    cx, cy, length, ang = _axis(pts)
    # keep the flat face towards the viewer (screen down) whichever way the
    # pin order runs; the pins themselves stay where they are
    if 90 < ang <= 270 or -270 <= ang < -90:
        ang -= 180
    w = length + 14
    h = w / 2 * 0.62
    o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
             f'<path d="M{-w / 2:.1f},4 L{w / 2:.1f},4 A{w / 2:.1f},{h:.1f} 0 0 0 {-w / 2:.1f},4 Z" '
             f'fill="#2f2f33" stroke="#111" stroke-width="1"/>'
             f'<line x1="{-w / 2 + 2:.1f}" y1="4" x2="{w / 2 - 2:.1f}" y2="4" stroke="#666" stroke-width="1"/>'
             f'</g>')
    _pin_dots(o, pts)
    return h - 4


def _potentiometer(o, comp, pts) -> float | bool:
    """Small trimmer with a thumb wheel; the middle leg is the wiper."""
    if len(pts) != 3:
        return False
    cx, cy, length, ang = _axis(pts)
    w = length + 16
    o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
             f'<rect x="{-w / 2:.1f}" y="-12" width="{w:.1f}" height="24" rx="3" '
             f'fill="#2f6fc4" stroke="#17427f" stroke-width="1"/>'
             f'<circle r="9" fill="#e8eef7" stroke="#17427f" stroke-width="1"/>'
             f'<path d="M0,-6.5 L0,6.5 M-6.5,0 L6.5,0" stroke="#17427f" stroke-width="1.6"/>'
             f'</g>')
    _pin_dots(o, (pts[0], pts[-1]))
    return 12.0


def _piezo(o, comp, pts) -> float | bool:
    if len(pts) != 2:
        return False
    cx, cy, length, _ = _axis(pts)
    r = max(length / 2 + 8, 16)
    _pin_dots(o, pts)
    o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#26262a" '
             f'stroke="#000" stroke-width="1"/>'
             f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="#6b6b70"/>')
    return r


def _button(o, comp, pts) -> float | bool:
    if len(pts) == 4:
        return _button_4(o, pts)
    if len(pts) != 2:
        return False
    cx, cy, length, ang = _axis(pts)
    s = min(max(length, 18), 30)
    _pin_dots(o, pts)
    o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
             f'<rect x="{-s / 2:.1f}" y="{-s / 2:.1f}" width="{s:.1f}" height="{s:.1f}" rx="2" '
             f'fill="#3a3a3e" stroke="#111" stroke-width="1"/>'
             f'<circle r="{s * 0.26:.1f}" fill="#1c1c1f" stroke="#555" stroke-width="1"/>'
             f'</g>')
    return s / 2


def _button_4(o, pts) -> float:
    """Tactile switch seen from above: the body reaches over its four legs, the legs show as
    small metal tabs, and a thin line on the body joins each pair that is connected inside
    (pins 1/1b and 2b/2 in library order)."""
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    senkrecht = abs(pts[1][1] - pts[0][1]) >= abs(pts[1][0] - pts[0][0])   # joined pairs run up/down
    hx = (x1 - x0) / 2 + (1.5 if senkrecht else -3.0)
    hy = (y1 - y0) / 2 + (-3.0 if senkrecht else 1.5)
    for x, y in pts:                      # tabs: from the hole to the body edge
        if senkrecht:
            o.append(f'<rect x="{x - 2.5:.1f}" y="{min(y, cy + (hy if y > cy else -hy)) - (0 if y > cy else 2.5):.1f}" '
                     f'width="5" height="{abs(y - cy) - hy + 2.5:.1f}" fill="#c4c4c8" stroke="#8a8a90" stroke-width=".6"/>')
        else:
            o.append(f'<rect x="{min(x, cx + (hx if x > cx else -hx)) - (0 if x > cx else 2.5):.1f}" y="{y - 2.5:.1f}" '
                     f'width="{abs(x - cx) - hx + 2.5:.1f}" height="5" fill="#c4c4c8" stroke="#8a8a90" stroke-width=".6"/>')
    o.append(f'<rect x="{cx - hx:.1f}" y="{cy - hy:.1f}" width="{2 * hx:.1f}" height="{2 * hy:.1f}" rx="2.5" '
             f'fill="#3a3a3e" stroke="#111" stroke-width="1"/>')
    for a, b in ((0, 1), (2, 3)):         # joined inside the switch
        (ax, ay), (bx, by) = pts[a], pts[b]
        if senkrecht:
            ay, by = (cy - hy + 3, cy + hy - 3) if ay < by else (cy + hy - 3, cy - hy + 3)
        else:
            ax, bx = (cx - hx + 3, cx + hx - 3) if ax < bx else (cx + hx - 3, cx - hx + 3)
        o.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#9a9aa2" stroke-width="1.4"/>')
    o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{min(hx, hy) * 0.5:.1f}" fill="#1c1c1f" stroke="#555" stroke-width="1"/>')
    return 7.0                             # label sits above the upper tabs


def _capacitor(o, comp, pts, electrolytic: bool) -> float | bool:
    if len(pts) != 2:
        return False
    cx, cy, length, ang = _axis(pts)
    _pin_dots(o, pts)
    if electrolytic:
        r = max(min(length / 2 + 4, 13), 8)
        # pin 1 is "+"; the minus stripe sits on the pin-2 side
        o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
                 f'<circle r="{r:.1f}" fill="#1d3f8c" stroke="#0d2557" stroke-width="1"/>'
                 f'<path d="M{r * 0.45:.1f},{-r * 0.89:.1f} A{r:.1f},{r:.1f} 0 0 1 {r * 0.45:.1f},{r * 0.89:.1f} Z" '
                 f'fill="#cfd8dc"/>'
                 f'<circle r="{r * 0.55:.1f}" fill="none" stroke="#8aa0c8" stroke-width="0.8"/>'
                 f'</g>')
        return r
    else:
        _leads(o, pts, cx, cy, 5, ang)
        o.append(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({ang:.1f})">'
                 f'<ellipse rx="7" ry="5.5" fill="#f0a830" stroke="#b07010" stroke-width="1"/>'
                 f'</g>')
    return 5.5


def carries_label(comp) -> bool:
    """True if the drawing has room for its own label (TO-92 body)."""
    prefix = "".join(ch for ch in comp.ref if ch.isalpha()).upper()
    return prefix == "Q" and len(comp.comp_def.pins) == 3


def draw_realistic(o: list[str], comp, pts: list[tuple[float, float]]) -> float | bool:
    """Append a realistic drawing of *comp*.

    Returns the drawing's extent above the pin line in pixels (for placing
    the label), or ``False`` if the part is not covered.
    """
    prefix = "".join(ch for ch in comp.ref if ch.isalpha()).upper()
    name = (comp.comp_def.name or "").lower()
    if getattr(comp.comp_def, "body", "") == "dip":
        return False
    if prefix == "R" or name == "resistor":
        return _resistor(o, comp, pts)
    if prefix in ("D", "LED") or "diode" in name or name == "led":
        colour = _led_colour(comp)
        return _led(o, comp, pts, colour) if colour else _diode(o, comp, pts)
    if prefix == "Q" and len(pts) == 2:      # phototransistor in an LED case
        return _led(o, comp, pts, "#dce9f0")
    if prefix in ("P", "RV") or "potentiometer" in name:
        return _potentiometer(o, comp, pts)
    if prefix == "LS" or name in ("buzzer", "speaker"):
        return _piezo(o, comp, pts)
    if prefix == "Q" or "transistor" in name:
        return _to92(o, comp, pts, comp.value)
    if prefix in ("S", "SW") or "button" in name or "switch" in name:
        return _button(o, comp, pts)
    if prefix == "C" or "capacitor" in name:
        pins = {p.name for p in comp.comp_def.pins}
        electro = "electrolytic" in name or "+" in pins
        return _capacitor(o, comp, pts, electro)
    return False


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
