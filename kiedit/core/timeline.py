"""Build timeline — replay a project's construction as discrete steps.

A circuit is built incrementally anyway (place / wire / connect), so its
presentation is a *replay*: empty board → +U1 → +R1 → … → wire by wire.
With a :class:`~kiedit.core.route_trace.RouteTrace` the replay also shows the
router negotiating — wires growing in, being ripped up, re-laid elsewhere —
which is the heart of the video export.

This module is the format-agnostic middle layer: it turns a finished project
(+ optional trace) into an ordered list of :class:`BuildStep` scenes, each a
renderable project snapshot with a caption, an optional explanation note and
a duration hint.  Exporters (HTML slides, PNG frames, video) live in
``kiedit/export/story.py`` and consume the timeline; rendering itself is
injected there, so this stays pure data logic (portable to the Swift core).

Pacing (the "meditative" knob):

- ``pacing="wire"`` — one step per wire; for slides and PDFs.
- ``pacing="segment"`` — wires grow a few holes per frame; for video.

Rip-ups are single fast steps either way (failures flash away, successes
grow slowly).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire
from kiedit.core.route_trace import EventKind, RouteTrace

# Auto-assigned net colours (names from the SVG renderer's palette), cycled
# in declaration order for nets without an explicit colour.
_PALETTE_CYCLE = [
    "blue", "green", "orange", "purple", "brown", "red", "gray", "yellow",
]


@dataclass
class BuildStep:
    """One frame of the build story: a scene snapshot plus presentation."""

    key: str                  # stable id, e.g. "place:R1", "route:VCC"
    kind: str                 # place | wire | route | grow | rip | reroute | final
    caption: str
    project: Project          # scene to render (shares board/components)
    wire_colors: list[str]    # colour per wire in the scene, by index
    note: str = ""            # optional longer explanation (manual, per step)
    duration: float = 1.0     # seconds hint for the video exporter
    iteration: int = 0        # router pass this step belongs to (0 = build)


@dataclass
class BuildTimeline:
    """Ordered build story of a project."""

    steps: list[BuildStep] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.steps)

    def __iter__(self):
        return iter(self.steps)


def _wire_key(w: Wire) -> tuple:
    return (w.net, tuple(w.path), w.layer)


def build_timeline(
    project: Project,
    trace: RouteTrace | None = None,
    *,
    place_trace=None,
    pacing: str = "wire",
    holes_per_frame: int = 3,
    net_colors: dict[str, str] | None = None,
    captions: dict[str, str] | None = None,
    notes: dict[str, str] | None = None,
    show_ripups: bool = True,
    place_duration: float = 1.2,
    move_duration: float = 0.18,
    wire_duration: float = 0.8,
    grow_duration: float = 0.12,
    rip_duration: float = 0.3,
    final_duration: float = 2.5,
) -> BuildTimeline:
    """Build the step-by-step story of *project*.

    Args:
        project: The finished project (board + components + wires).
        trace: Optional router trace; when given, autorouted wires replay
            through the negotiation (grow / rip / re-lay) instead of simply
            appearing.
        place_trace: Optional :class:`~kiedit.core.placer.PlacementTrace`;
            when given, the story opens with the components *settling* into
            place (one frame per annealing snapshot) instead of the
            one-by-one placement intro.
        pacing: ``"wire"`` (one step per wire) or ``"segment"`` (wires grow
            *holes_per_frame* holes per step — for video).
        net_colors: ``{net: colour}`` overrides; unknown nets are auto-cycled.
        captions: ``{step_key: text}`` caption overrides (keys like
            ``"place:R1"``, ``"route:VCC"``, ``"rip:q1:2"``).
        notes: ``{step_key: text}`` optional explanation per step.
        show_ripups: Include rip-up/re-route steps (else only the final
            wiring of each pass survives into the story).
        *_duration: Seconds hints per step kind, consumed by the video
            exporter (slides ignore them).

    Returns:
        The :class:`BuildTimeline`.
    """
    if pacing not in ("wire", "segment"):
        raise ValueError(f"Unknown pacing '{pacing}' (use 'wire' or 'segment')")
    captions = captions or {}
    notes = notes or {}
    colors = dict(net_colors or {})
    _cycle = iter(())

    def colour(net: str) -> str:
        nonlocal _cycle
        if net not in colors:
            nxt = next(_cycle, None)
            if nxt is None:
                _cycle = iter(_PALETTE_CYCLE)
                nxt = next(_cycle)
            colors[net] = nxt
        return colors[net]

    timeline = BuildTimeline()
    scene_comps: list = []
    scene_wires: list[Wire] = []

    def snapshot(extra: Wire | None = None) -> tuple[Project, list[str]]:
        wires = scene_wires + ([extra] if extra is not None else [])
        proj = Project(
            name=project.name, board=project.board,
            components=list(scene_comps), wires=list(wires),
        )
        return proj, [colour(w.net) for w in wires]

    def add_step(key: str, kind: str, caption: str, duration: float,
                 iteration: int = 0, extra: Wire | None = None) -> None:
        proj, wc = snapshot(extra)
        timeline.steps.append(BuildStep(
            key=key, kind=kind,
            caption=captions.get(key, caption),
            note=notes.get(key, ""),
            project=proj, wire_colors=wc,
            duration=duration, iteration=iteration,
        ))

    def add_wire_growth(wire: Wire, key: str, kind: str, caption: str,
                        iteration: int = 0) -> None:
        """One step (pacing=wire) or several growing partials (segment)."""
        if pacing == "segment" and len(wire.path) > 2:
            for i, k in enumerate(range(2, len(wire.path), holes_per_frame)):
                partial = Wire(net=wire.net, path=wire.path[:k],
                               layer=wire.layer)
                add_step(f"{key}:f{i}", "grow", caption, grow_duration,
                         iteration, extra=partial)
        # The completed wire lingers (wire_duration) — growth frames tick by.
        scene_wires.append(wire)
        add_step(key, kind, caption, wire_duration, iteration)

    # ── Phase 1: components appear ──────────────────────────────────
    if place_trace is not None and place_trace.snapshots:
        # Autoplace flow: all components are present and *settle* into place.
        from kiedit.core.placer import snapshot_components
        scene_comps.extend(project.components)
        for i, snap in enumerate(place_trace.snapshots):
            comps = snapshot_components(project, snap)
            proj = Project(name=project.name, board=project.board,
                           components=comps, wires=[])
            timeline.steps.append(BuildStep(
                key=f"move:{i}", kind="move",
                caption=captions.get(f"move:{i}", snap.caption),
                note=notes.get(f"move:{i}", ""),
                project=proj, wire_colors=[], duration=move_duration,
            ))
    else:
        # Manual flow: components are placed one by one (list = placement order).
        for comp in project.components:
            scene_comps.append(comp)
            label = comp.value or comp.comp_def.name
            add_step(f"place:{comp.ref}", "place",
                     f"{comp.ref} ({label}) platzieren", place_duration)

    # ── Split wires: manual vs. routed (covered by the trace) ───────
    routed_final: list[Wire] = []
    if trace is not None and trace.events:
        live: list[Wire] = []
        for ev in trace.events:
            if ev.kind in (EventKind.WIRE_ADDED, EventKind.WIRE_REROUTED):
                live.append(Wire(net=ev.net, path=list(ev.path),
                                 layer=ev.layer or "B.Cu"))
            elif ev.kind is EventKind.WIRE_RIPPED:
                key = (ev.net, tuple(ev.path), ev.layer or "B.Cu")
                for i, w in enumerate(live):
                    if _wire_key(w) == key:
                        del live[i]
                        break
        routed_final = live

    routed_counts = Counter(_wire_key(w) for w in routed_final)
    manual: list[Wire] = []
    for w in project.wires:
        k = _wire_key(w)
        if routed_counts.get(k, 0) > 0:
            routed_counts[k] -= 1
        else:
            manual.append(w)

    # ── Phase 2: manual wires ────────────────────────────────────────
    seen_nets: Counter = Counter()
    for w in manual:
        seen_nets[w.net] += 1
        suffix = f":{seen_nets[w.net]}" if seen_nets[w.net] > 1 else ""
        add_wire_growth(w, f"wire:{w.net}{suffix}", "wire",
                        f"{w.net} verdrahten")

    # ── Phase 3: replay the router trace ────────────────────────────
    if trace is not None and trace.events:
        _replay_trace(trace, add_step, add_wire_growth, scene_wires,
                      routed_final, show_ripups=show_ripups,
                      rip_duration=rip_duration)

    # ── Final frame ──────────────────────────────────────────────────
    n_passes = trace.iterations if trace is not None and trace.events else 0
    detail = (f"{len(project.wires)} Drähte"
              + (f", {n_passes} Pässe" if n_passes > 1 else ""))
    add_step("final", "final", f"Fertig — {detail}", final_duration)
    return timeline


def _replay_trace(trace, add_step, add_wire_growth, scene_wires,
                  routed_final, *, show_ripups: bool,
                  rip_duration: float) -> None:
    """Replay wire events grouped per (kind, net) run.

    The router emits, per net and pass, all rips then all re-lays
    consecutively — each run becomes one rip step / one growth sequence.
    With ``show_ripups=False`` intermediate passes are skipped entirely and
    only the surviving wiring (*routed_final*) is grown in.
    """
    if not show_ripups:
        seen: Counter = Counter()
        for w in routed_final:
            seen[w.net] += 1
            suffix = f":{seen[w.net]}" if seen[w.net] > 1 else ""
            add_wire_growth(w, f"route:{w.net}{suffix}", "route",
                            f"{w.net} verdrahten")
        return

    wire_kinds = (EventKind.WIRE_ADDED, EventKind.WIRE_RIPPED,
                  EventKind.WIRE_REROUTED)
    events = [e for e in trace.events if e.kind in wire_kinds]
    route_seen: Counter = Counter()

    i = 0
    while i < len(events):
        ev = events[i]
        # Collect the consecutive run of the same kind + net + pass.
        run = [ev]
        j = i + 1
        while (j < len(events) and events[j].kind is ev.kind
               and events[j].net == ev.net
               and events[j].iteration == ev.iteration):
            run.append(events[j])
            j += 1
        i = j

        if ev.kind is EventKind.WIRE_RIPPED:
            keys = {(e.net, tuple(e.path), e.layer or "B.Cu") for e in run}
            scene_wires[:] = [w for w in scene_wires
                              if (w.net, tuple(w.path), w.layer) not in keys]
            add_step(f"rip:{ev.net}:{ev.iteration}", "rip",
                     f"Pass {ev.iteration}: {ev.net} aufreißen",
                     rip_duration, ev.iteration)
        else:
            kind = ("route" if ev.kind is EventKind.WIRE_ADDED else "reroute")
            if kind == "route":
                route_seen[ev.net] += 1
                n = route_seen[ev.net]
                base = f"route:{ev.net}" + (f":{n}" if n > 1 else "")
                caption = f"{ev.net} verdrahten"
            else:
                base = f"reroute:{ev.net}:{ev.iteration}"
                caption = f"Pass {ev.iteration}: {ev.net} neu verlegen"
            for k, e in enumerate(run):
                wire = Wire(net=e.net, path=list(e.path),
                            layer=e.layer or "B.Cu")
                key = base + (f":w{k}" if len(run) > 1 else "")
                add_wire_growth(wire, key, kind, caption, ev.iteration)
