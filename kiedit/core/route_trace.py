"""Observable event stream for the autorouter.

The router emits a chronological :class:`RouteTrace` of :class:`RouteEvent`
objects as it works — nets started, wires laid, wires ripped up and
rerouted.  The final wiring is just the last frame; the *trace* is the
whole movie.

This is the foundation for the step-by-step build/video export: a replay
plays the trace back frame by frame (wire grows in, a failed attempt
blinks away, a route is torn up and re-laid elsewhere).  Designing it in
from the start means the router is observable rather than a black box that
only returns its final result.

Pure data, zero UI / render dependencies — portable to the Swift core.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EventKind(str, Enum):
    """Kinds of events a router run can emit, in rough lifecycle order."""

    ITERATION_STARTED = "iteration_started"   # a rip-up/reroute pass began
    NET_STARTED = "net_started"               # began routing a net
    WIRE_ADDED = "wire_added"                 # a segment was laid down
    WIRE_RIPPED = "wire_ripped"               # a laid segment was torn up
    WIRE_REROUTED = "wire_rerouted"           # a segment was re-laid elsewhere
    NET_ROUTED = "net_routed"                 # a net is fully connected
    NET_FAILED = "net_failed"                 # a net could not be routed
    ROUTE_COMPLETE = "route_complete"         # the run finished


@dataclass
class RouteEvent:
    """A single thing that happened during routing.

    *path* is the ordered list of ``(row, col)`` grid positions the wire
    segment passes through; *layer* is the copper layer it sits on.  For
    net-level events (``NET_STARTED`` etc.) *path* is ``None``.
    """

    kind: EventKind
    seq: int = 0                                    # monotonic order in the run
    iteration: int = 0                              # which rip-up pass
    net: str | None = None
    path: list[tuple[int, int]] | None = None
    layer: str | None = None
    info: str = ""


@dataclass
class RouteTrace:
    """Ordered log of everything a router run did."""

    events: list[RouteEvent] = field(default_factory=list)

    def emit(
        self,
        kind: EventKind,
        *,
        iteration: int = 0,
        net: str | None = None,
        path: list[tuple[int, int]] | None = None,
        layer: str | None = None,
        info: str = "",
    ) -> RouteEvent:
        """Append an event, stamping it with the next sequence number."""
        ev = RouteEvent(
            kind=kind,
            seq=len(self.events),
            iteration=iteration,
            net=net,
            path=list(path) if path is not None else None,
            layer=layer,
            info=info,
        )
        self.events.append(ev)
        return ev

    def of_kind(self, *kinds: EventKind) -> list[RouteEvent]:
        """All events matching any of *kinds*, in order."""
        wanted = set(kinds)
        return [e for e in self.events if e.kind in wanted]

    @property
    def iterations(self) -> int:
        """Number of rip-up/reroute passes the run took (>= 1)."""
        return max((e.iteration for e in self.events), default=0) + 1

    def __len__(self) -> int:
        return len(self.events)
