"""Jupyter-notebook-friendly API for breadboard and perfboard design.

Usage in a notebook cell::

    from kiedit.ui import Breadboard

    bb = Breadboard("half")           # 400-point breadboard
    bb.place("R1", "a3", "a7", "100k")
    bb.wire("a3", "b3", color="red")
    bb                                 # → renders SVG inline
"""

from __future__ import annotations

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, ComponentDef, Pin
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards import make_breadboard
from kiedit.core.library.boards.generic import make_generic
from kiedit.core.library.components import get_component, list_components
from kiedit.core.route_trace import RouteTrace
from kiedit.core.router import autoroute as _autoroute
from kiedit.ui.svg_render import render_board_svg


# ── Address parsing ──────────────────────────────────────────────────


def parse_addr(addr: str | tuple[int, int], board=None) -> tuple[int, int]:
    """Parse a board address to (row, col) — 0-based internally.

    Accepted formats:
        "a3"        → row 0, col 2  (letter + 1-based column)
        "e15"       → row 4, col 14
        (4, 14)     → row 4, col 14 (pass-through)

    With a ``board`` that carries row labels (a breadboard with power
    rails), the labels decide: "t+5" is the top plus rail, column 5, and
    "a3" is whatever row is labelled "a".
    """
    if isinstance(addr, tuple):
        return addr
    addr = addr.strip().lower()
    labels = getattr(board, "row_labels", None)
    if labels:
        for label in sorted(labels, key=len, reverse=True):
            rest = addr[len(label):]
            if addr.startswith(label) and rest.isdigit():
                return (labels.index(label), int(rest) - 1)
        raise ValueError(
            f"Invalid address '{addr}'. Rows on this board: {', '.join(labels)} "
            f"(e.g. 'a3', 't+1')."
        )
    if len(addr) < 2 or not addr[0].isalpha() or not addr[1:].isdigit():
        raise ValueError(
            f"Invalid address '{addr}'. Use letter+number like 'a3' or 'e15'."
        )
    row = ord(addr[0]) - ord("a")
    col = int(addr[1:]) - 1  # 1-based → 0-based
    return (row, col)


def fmt_addr(row: int, col: int, board=None) -> str:
    """Format (row, col) back to display string like 'a3' (or 't+5')."""
    if board is not None:
        return f"{board.row_label(row)}{col + 1}"
    letter = chr(ord("a") + row) if 0 <= row <= 25 else str(row)
    return f"{letter}{col + 1}"


# ── Component type helpers ───────────────────────────────────────────

_REF_TYPES = {
    "R": "Resistor", "C": "Capacitor", "D": "LED/Diode",
    "U": "IC", "L": "Inductor", "Q": "Transistor",
    "J": "Connector", "V": "Source", "S": "Switch",
}


def _ref_prefix(ref: str) -> str:
    return "".join(ch for ch in ref if ch.isalpha()).upper()


# ── Board wrapper classes ────────────────────────────────────────────


class _BoardBase:
    """Common functionality for Breadboard and Perfboard wrappers."""

    def __init__(self, board: Board, name: str = ""):
        self._board = board
        self._project = Project(name=name or board.name, board=board)
        self._wire_colors: list[str] = []
        self._pending: dict[str, set[tuple[int, int]]] = {}
        self._pending_colors: dict[str, str] = {}
        self._next_net: int = 1
        self._trace = RouteTrace()   # accumulated over autoroute() calls
        # Logical net labels (schematic-style): name -> [pin/hole specs].
        # Position-independent, so they survive placement optimisation.
        self._labels: dict[str, list] = {}
        self._label_colors: dict[str, str] = {}
        self._place_trace = None     # last autoplace() PlacementTrace
        # Text flags next to holes ("+9 V", "U_e") — display only.
        self._notes: list[tuple[int, int, str, str]] = []
        self._rail_colors: dict[int, str] = {}   # rail row -> line colour
        self._cols: tuple[int, int] | None = None   # drawn columns, see crop()

    # ── Address & pin resolution ────────────────────────────────

    def _resolve(self, addr) -> tuple[int, int]:
        """Resolve a grid address *or* a component-pin ref like ``"R1.2"``.

        Accepted forms:
            "a3"          → grid address
            (2, 4)        → grid position
            "R1.2"        → pin 2 of component R1
            "U1.VCC"      → pin named VCC of component U1
        """
        if isinstance(addr, tuple):
            return addr
        if isinstance(addr, str) and "." in addr:
            comp, pin_name = self._resolve_pin(addr)
            for name, r, c in comp.pin_positions():
                if name == pin_name:
                    return (r, c)
        return parse_addr(addr, self._board)

    def _resolve_pin(self, addr: str):
        """Resolve a ``"Ref.pin"`` string to ``(Component, pin_name)``.

        The pin part may be the pin name (``"U1.VCC"``) or its number
        (``"U1.7"``); the canonical pin *name* is returned.
        """
        ref, pin_id = addr.split(".", 1)
        comp = next(
            (c for c in self._project.components if c.ref == ref), None
        )
        if comp is None:
            raise ValueError(f"Component '{ref}' not found")
        for pin in comp.comp_def.pins:
            if pin_id == pin.name or pin_id == pin.pin_number:
                return comp, pin.name
        available = ", ".join(
            f"{p.pin_number}({p.name})" for p in comp.comp_def.pins
        )
        raise ValueError(
            f"Pin '{pin_id}' not found on {ref}. Available: {available}"
        )

    # ── Placement ────────────────────────────────────────────────

    def place(self, ref: str, pin1, pin2, value: str = "",
              polarized: bool = False,
              pins: tuple[str, str] | None = None):
        """Place a 2-pin component between two positions.

        >>> bb.place("R1", "a3", "a7", "100k")
        >>> bb.place("D1", "c5", "c6", "Red LED")
        >>> bb.place("C1", "a1", "a3", "10uF", polarized=True)  # + on pin 1

        With ``polarized=True`` pin 1 is the positive terminal ("+") and
        pin 2 the negative ("-") — shown with a polarity marker in the SVG.
        ``pins`` names the two legs, e.g. ``("A", "K")`` for a diode.
        """
        r1, c1 = parse_addr(pin1, self._board)
        r2, c2 = parse_addr(pin2, self._board)
        dr, dc = r2 - r1, c2 - c1

        n1, n2 = pins or (("+", "-") if polarized else ("1", "2"))
        comp_def = ComponentDef(
            name=_REF_TYPES.get(_ref_prefix(ref), "Component"),
            pins=[
                Pin(name=n1, row_offset=0, col_offset=0, pin_number="1"),
                Pin(name=n2, row_offset=dr, col_offset=dc, pin_number="2"),
            ],
        )
        comp = Component(
            ref=ref, comp_def=comp_def,
            row=r1, col=c1, value=value,
        )
        self._project.add_component(comp)
        return self

    def place_lib(self, ref: str, position, component_name: str,
                  value: str = "", rotation: str = "R0"):
        """Place a component from the library at a grid position.

        >>> bb.place_lib("U1", "a1", "NE555")
        >>> bb.place_lib("Q1", "c5", "Transistor_NPN", "2N2222")
        >>> bb.place_lib("U2", (3, 0), "74HCT08", rotation="R90")
        """
        from kiedit.core.model.component import Rotation
        comp_def = get_component(component_name)
        r, c = parse_addr(position, self._board)
        rot = Rotation[rotation] if isinstance(rotation, str) else rotation
        comp = Component(
            ref=ref, comp_def=comp_def,
            row=r, col=c, value=value, rotation=rot,
        )
        self._project.add_component(comp)
        return self

    def wire(self, *points: str | tuple[int, int],
             color: str = "blue", net: str = ""):
        """Add a wire through one or more points.

        >>> bb.wire("a3", "b3", "b7", color="red")
        """
        if len(points) < 2:
            raise ValueError("Wire needs at least 2 points.")
        path = [self._resolve(p) for p in points]
        if not net:
            net = f"N{len(self._project.wires) + self._next_net}"
        self._project.add_wire(Wire(net=net, path=path))
        for rc in path:                       # named points = connection intent
            self._project.mark_pin_connected(*rc)
        self._wire_colors.append(color)
        return self

    def connect(self, *points: str | tuple[int, int], net: str = "",
                color: str = "blue"):
        """Declare pads that should be connected — call autoroute() to wire.

        Points can be grid addresses or component-pin refs::

            bb.connect("a5", "e6", net="VCC", color="red")
            bb.connect("R1.2", "U1.TRIG", net="sig", color="green")
        """
        if len(points) < 2:
            raise ValueError("connect() needs at least 2 points.")
        if not net:
            net = f"N{self._next_net}"
            self._next_net += 1
        pads = self._pending.setdefault(net, set())
        for p in points:
            rc = self._resolve(p)
            pads.add(rc)
            self._project.mark_pin_connected(*rc)   # declared connection intent
        self._pending_colors[net] = color
        return self

    def no_connect(self, *pins: str):
        """Mark component pins as intentionally unconnected.

        Silences the dangling-pin / red no-connect marker for pins that are
        meant to be open (unused IC pins, NC legs).  Takes component-pin refs::

            pb.no_connect("U1.7", "U1.NC")

        The flag persists; re-wiring the pin clears it again as usual.
        """
        for pin_ref in pins:
            comp, pin_name = self._resolve_pin(pin_ref)
            comp.no_connect.add(pin_name)
        return self

    def net(self, name: str, *pins, color: str = "blue"):
        """Declare a logical net — schematic-style net label.

        Every listed pin (or raw board hole) belongs to net *name*; no wire is
        drawn and no position is fixed, so the label sticks to the pin even
        when ``autoplace()`` moves its component.  ``autoroute()`` wires them.

        >>> pb.net("GND", "U1.8", "R2.2", "C1.2")
        >>> pb.net("VCC", "U1.16", (0, 0))      # raw hole = fixed anchor

        Calls with the same name accumulate.
        """
        if not pins:
            raise ValueError("net() needs at least one pin")
        self._labels.setdefault(name, []).extend(pins)
        self._label_colors[name] = color
        for p in pins:                       # declare connection intent
            try:
                self._project.mark_pin_connected(*self._resolve(p))
            except (ValueError, KeyError):
                pass
        return self

    def _resolved_labels(self) -> dict[str, list[tuple[int, int]]]:
        """Net labels resolved to current holes (recomputed each call)."""
        return {name: [self._resolve(p) for p in points]
                for name, points in self._labels.items()}

    def autoroute(self):
        """Route all declared connections — ``connect()`` pads and ``net()``
        labels — and clear the pending list afterwards (labels persist)."""
        connections = {k: list(v) for k, v in self._pending.items()}
        for name, holes in self._resolved_labels().items():
            merged = connections.get(name, []) + holes
            connections[name] = list(dict.fromkeys(merged))   # de-dup, ordered
        if not connections:
            return self
        wires = _autoroute(self._project, connections, trace=self._trace)
        for w in wires:
            col = (self._pending_colors.get(w.net)
                   or self._label_colors.get(w.net, "blue"))
            self._wire_colors.append(col)
        self._pending.clear()
        self._pending_colors.clear()
        return self

    # ── Placement optimisation ───────────────────────────────────

    def _place_nets(self):
        """Build the placer's logical nets from *all* declared connectivity.

        Merges, by net name: ``net()`` labels, already-drawn wires (via the
        geometric netlist), and open ``connect()`` declarations — so a "first
        setting" that mixes labels and hand-drawn wires (as in a KiCad
        schematic) is honoured in full.
        """
        from kiedit.core.placer import PlaceNet
        proj = self._project
        by_ref = {c.ref: c for c in proj.components}
        # name -> ({(ref,pin): (Component, Pin)}, {anchor holes})
        groups: dict[str, tuple[dict, set]] = {}

        def slot(name):
            return groups.setdefault(name, ({}, set()))

        def add_pin(name, comp, pin_name):
            pin = next((p for p in comp.comp_def.pins if p.name == pin_name),
                       None)
            if pin is not None:
                slot(name)[0][(comp.ref, pin_name)] = (comp, pin)

        def add_hole(name, hole):
            comp = proj.component_at(*hole)
            if comp is not None:
                for pn, r, c in comp.pin_positions():
                    if (r, c) == hole:
                        add_pin(name, comp, pn)
                        return
            slot(name)[1].add(hole)

        for name, points in self._labels.items():           # net() labels
            for p in points:
                if isinstance(p, str) and "." in p:
                    comp, pin_name = self._resolve_pin(p)
                    add_pin(name, comp, pin_name)
                else:
                    add_hole(name, self._resolve(p))
        for net in proj.netlist().nets:                      # drawn wires
            for name in net.declared:
                for (ref, pin_name) in net.pins:
                    if ref in by_ref:
                        add_pin(name, by_ref[ref], pin_name)
        for name, holes in self._pending.items():            # open connect()s
            for h in holes:
                add_hole(name, h)

        return [PlaceNet(name=name, pins=list(pins.values()),
                         anchors=list(anchors))
                for name, (pins, anchors) in groups.items()]

    def autoplace(self, *, fixed=None, seed: int = 0, epochs: int = 80):
        """Re-place the components to minimise wirelength, then re-route.

        Uses the logical netlist from ``net()`` labels: simulated annealing
        moves the components (HPWL cost), then the old wiring is discarded and
        the nets are routed afresh — one call, one combined story.  Components
        named in *fixed* (and those in board fixed-zones) stay put.

        >>> pb.net("GND", "U1.8", "R1.2"); pb.autoplace(fixed=["J1"])
        """
        from kiedit.core.placer import PlacementTrace, optimize_placement
        nets = self._place_nets()
        if not any(n.pins for n in nets):
            raise ValueError(
                "autoplace() needs logical nets — declare them with pb.net(...) "
                "or draw/connect some wires first"
            )
        self._place_trace = PlacementTrace()
        optimize_placement(self._project, nets, fixed=set(fixed or ()),
                           seed=seed, epochs=epochs, trace=self._place_trace)

        # The old wiring belonged to the old placement — drop everything and
        # re-route from the (now repositioned) logical nets, so labels AND
        # hand-drawn connections are both reinstated.
        self._project.wires.clear()
        self._wire_colors.clear()
        self._pending.clear()
        self._trace = RouteTrace()
        connections: dict[str, list[tuple[int, int]]] = {}
        for pn in nets:
            holes = list(pn.anchors)
            for comp, pin in pn.pins:
                dr, dc = pin.rotated(comp.rotation)
                holes.append((comp.row + dr, comp.col + dc))
            holes = list(dict.fromkeys(holes))      # de-dup, keep order
            if len(holes) >= 2:
                connections[pn.name] = holes
        if connections:
            wires = _autoroute(self._project, connections, trace=self._trace)
            for w in wires:
                col = (self._label_colors.get(w.net)
                       or self._pending_colors.get(w.net, "blue"))
                self._wire_colors.append(col)
        self._pending_colors.clear()
        return self

    def remove(self, ref: str):
        """Remove a component by reference designator."""
        self._project.remove_component(ref)
        return self

    # ── Display ──────────────────────────────────────────────────

    def show(self):
        """Explicitly render the board.

        In Jupyter, returns a display object; outside Jupyter, returns
        the SVG string.
        """
        svg = self._render_svg()
        try:
            from IPython.display import SVG, display
            display(SVG(data=svg))
        except ImportError:
            return svg
        return self

    def note(self, addr, text: str, color: str = "#333"):
        """Put a small text flag next to a hole — display only.

        >>> bb.note("t+1", "+9 V", color="red")
        >>> bb.note("j3", "U_e")
        """
        r, c = self._resolve(addr)
        self._notes.append((r, c, text, color))
        return self

    def rail_color(self, rail: str, color: str):
        """Colour a power rail by what it carries, e.g. ground in black.

        By default "+" rails are red and "−" rails blue.  With a split
        supply (+9 V / 0 V / −9 V) one pair carries ground, and a red line
        for 0 V would mislead:

        >>> bb.rail_color("t-", "black")
        """
        labels = self._board.row_labels or []
        if rail not in labels or labels.index(rail) not in self._board.bus_rows:
            raise ValueError(f"'{rail}' is not a power rail on this board")
        self._rail_colors[labels.index(rail)] = color
        return self

    def crop(self, first: int | None = None, last: int | None = None,
             margin: int = 1):
        """Draw only columns *first* … *last* (1-based) — display only.

        Without arguments the range follows the parts and wires on the board.

        >>> bb.crop()          # just the area in use
        >>> bb.crop(1, 25)
        """
        used = [c for _, c in self._project.used_pads()]
        lo = first - 1 if first else min(used, default=0) - margin
        hi = last - 1 if last else max(used, default=self._board.cols) + margin
        self._cols = (max(0, lo), min(self._board.cols - 1, hi))
        return self

    def _render_svg(self, realistic: bool = False) -> str:
        return render_board_svg(
            self._project,
            wire_colors=self._wire_colors,
            title=self._project.name,
            notes=self._notes,
            rail_colors=self._rail_colors,
            realistic=realistic,
            cols=self._cols,
        )

    def _repr_svg_(self) -> str:
        """Jupyter auto-display hook."""
        return self._render_svg()

    # ── Info ─────────────────────────────────────────────────────

    def info(self) -> str:
        """Text summary of the board state."""
        p = self._project
        lines = [
            f"Board: {self._board.name}",
            f"Grid:  {self._board.rows} × {self._board.cols}  "
            f"({self._board.width_mm:.1f} × {self._board.height_mm:.1f} mm)",
            f"Components: {len(p.components)}",
        ]
        for comp in p.components:
            pins = comp.pin_positions()
            addrs = ", ".join(fmt_addr(r, c, self._board) for _, r, c in pins)
            lines.append(f"  {comp.ref:6s} {comp.value or comp.comp_def.name:15s} @ {addrs}")
        lines.append(f"Wires: {len(p.wires)}")
        for i, wire in enumerate(p.wires):
            clr = self._wire_colors[i] if i < len(self._wire_colors) else "?"
            addrs = " → ".join(fmt_addr(r, c, self._board) for r, c in wire.path)
            lines.append(f"  {wire.net:6s} [{clr:6s}] {addrs}")
        return "\n".join(lines)

    def check(self, *, power: bool = True, decoupling: bool = False):
        """Run the ERC/DRC rule checker; return a list of findings.

        >>> for f in pb.check(): print(f)

        ``power`` warns about unconnected IC power pins (on); ``decoupling``
        warns about ICs without a nearby decoupling cap (off — fuzzy, opt in).
        """
        from kiedit.core.rules import check as _check
        return _check(self._project, power=power, decoupling=decoupling)

    def __repr__(self):
        n = len(self._project.components)
        w = len(self._project.wires)
        return f"<{type(self).__name__} {self._board.name!r} — {n} components, {w} wires>"

    # ── Export ───────────────────────────────────────────────────

    @property
    def project(self) -> Project:
        """Access the underlying Project for advanced use / export."""
        return self._project

    def export_jig(self, path: str, mode: str = "breadboard"):
        """Export a 3D-printable jig (requires cadquery)."""
        from kiedit.export.jig3d import export_jig
        return export_jig(self._project, path, mode=mode)

    def export_svg(self, path: str, realistic: bool = False):
        """Save the current SVG to a file (``realistic=True``: part drawings)."""
        from pathlib import Path
        Path(path).write_text(self._render_svg(realistic), encoding="utf-8")
        return path

    # ── Step-by-step story export ────────────────────────────────

    def timeline(self, **kwargs):
        """Build the step-by-step :class:`BuildTimeline` of this board.

        Replays placement, manual wires, and — if ``autoroute()`` ran — the
        router's negotiation (grow / rip-up / re-lay).  Keyword args are
        passed to :func:`kiedit.core.timeline.build_timeline` (``pacing``,
        ``captions``, ``notes``, ``show_ripups``, durations, …).
        """
        from kiedit.core.timeline import build_timeline
        net_colors = {w.net: c for w, c in
                      zip(self._project.wires, self._wire_colors)}
        kwargs.setdefault("net_colors", net_colors)
        trace = self._trace if self._trace.events else None
        return build_timeline(self._project, trace,
                              place_trace=self._place_trace, **kwargs)

    def export_story(self, path: str, **kwargs):
        """Export the build story as self-contained HTML slides.

        >>> pb.export_story("chaser.html")

        Timeline kwargs (``pacing``, ``captions``, …) are accepted too.
        """
        from kiedit.export.story import export_story_html
        title = kwargs.pop("title", self._project.name)
        return export_story_html(self.timeline(**kwargs), path, title=title)

    def export_story_video(self, path: str, *, fps: int = 30,
                           scale: float = 2.0, audio: str | None = None,
                           pace: float = 1.0, caption_band: bool = True,
                           realistic: bool = True,
                           portrait: bool = False,
                           **kwargs):
        """Export the build story as an mp4 (needs cairosvg + ffmpeg).

        Defaults to segment pacing: successful routes grow in slowly,
        rip-ups flash away — the meditative autorouter replay.

        ``pace`` stretches all step durations (e.g. 2.5 for a build-along
        tutorial); ``caption_band`` shows each step's note in the frame;
        ``realistic`` draws resistors, LEDs, transistors … as parts;
        ``portrait`` sets the drawing on a 9:16 page (shorts) — combine it
        with :meth:`crop`, or the board gets small.

        >>> pb.export_story_video("chaser.mp4")
        """
        from kiedit.export.story import export_story_video
        kwargs.setdefault("pacing", "segment")

        def render(project, wire_colors, caption):
            return render_board_svg(
                project, wire_colors=wire_colors,
                title=None if portrait else caption, show_nc=False,
                notes=self._notes, rail_colors=self._rail_colors,
                realistic=realistic, cols=self._cols)

        return export_story_video(self.timeline(**kwargs), path,
                                  fps=fps, scale=scale, audio=audio,
                                  pace=pace, caption_band=caption_band,
                                  portrait=portrait,
                                  title=self._project.name, render=render)


class Breadboard(_BoardBase):
    """A breadboard for interactive circuit building in Jupyter.

    Args:
        size: "full" (830pt, 63 cols), "half" (400pt, 30 cols),
              or "mini" (170pt, 17 cols).

    Example::

        bb = Breadboard("half")
        bb.place("R1", "a3", "a7", "100k")
        bb.place("D1", "c10", "c11", "Red")
        bb.wire("a7", "c10", color="green")
        bb  # → SVG
    """

    def __init__(self, size: str = "half", rails: bool = False):
        board = make_breadboard(size, rails=rails)
        super().__init__(board, name=f"Breadboard {size}")

    def place_ic(self, ref: str, col, component_name: str, value: str = "",
                 flip: bool = False):
        """Seat a DIP IC across the centre channel, pin 1 at bottom left.

        ``col`` is the 1-based leftmost column the IC occupies (or an
        address like "e10" whose column is used).  Pins 1 … n/2 go into
        row f from left to right, pins n/2+1 … n come back along row e —
        the view from above with the notch on the left, exactly as the chip
        sits in the board.

        ``flip=True`` turns the chip by 180°: notch on the right, pin 1 at
        the top right.  Useful when the upper supply pin should face the
        upper rail (LM324: pin 4 = V+ then sits in row e).

        >>> bb.place_ic("U1", 10, "LM324")
        >>> bb.place_ic("U1", 10, "LM324", flip=True)
        """
        lib = get_component(component_name)
        n = len(lib.pins)
        if n % 2 or n < 4:
            raise ValueError(f"{component_name} is not a DIP package ({n} pins)")
        b = self._board
        if b.gap_after_row is None:
            raise ValueError("place_ic() needs a breadboard with a centre channel")
        c0 = (parse_addr(col, b)[1] if isinstance(col, str) else int(col) - 1)
        if c0 < 0 or c0 + n // 2 > b.cols:
            raise ValueError(f"{component_name} does not fit at column {c0 + 1}")
        names = {p.pin_number: p.name for p in lib.pins}
        e_row = b.gap_after_row          # last row above the channel
        half = n // 2
        pins = [Pin(name=names[str(i)], row_offset=1, col_offset=i - 1,
                    pin_number=str(i)) for i in range(1, half + 1)]
        pins += [Pin(name=names[str(i)], row_offset=0, col_offset=n - i,
                     pin_number=str(i)) for i in range(half + 1, n + 1)]
        if flip:   # 180°: row f <-> e, columns mirrored
            pins = [Pin(name=p.name, row_offset=1 - p.row_offset,
                        col_offset=half - 1 - p.col_offset, pin_number=p.pin_number)
                    for p in pins]
        comp_def = ComponentDef(
            name=lib.name, category="ic", pins=pins,
            kicad_symbol=lib.kicad_symbol, kicad_footprint=lib.kicad_footprint,
            description=lib.description, body="dip",
        )
        comp = Component(ref=ref, comp_def=comp_def, row=e_row, col=c0,
                         value=value or lib.name)
        self._project.add_component(comp)
        return self


class Perfboard(_BoardBase):
    """A generic perfboard for interactive circuit building in Jupyter.

    Args:
        rows: Number of rows.
        cols: Number of columns.
        pitch: Grid pitch in mm (default 2.54).

    Addressing uses (row, col) tuples or letter+number ("a3").

    Example::

        pb = Perfboard(20, 30)
        pb.place("R1", (2, 3), (2, 7), "10k")
        pb
    """

    def __init__(self, rows: int = 20, cols: int = 30, pitch: float = 2.54):
        board = make_generic(rows, cols, pitch)
        super().__init__(board, name=f"Perfboard {rows}×{cols}")


# ── Convenience function ─────────────────────────────────────────────


def show(board_wrapper: _BoardBase):
    """Display a board. Same as ``board_wrapper.show()``."""
    return board_wrapper.show()
