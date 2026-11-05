"""Wire model — connections between pads on the perfboard."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Wire:
    """A wire connecting pads on the perfboard.

    A wire has a net name and a path of grid positions it passes through.
    On a real perfboard this is a physical wire soldered between holes.
    """
    net: str                           # Net name, e.g., "VCC", "N1"
    path: list[tuple[int, int]]        # Ordered list of (row, col) grid positions
    # B.Cu is the solder side — where an ordinary perfboard wire goes, and the
    # router's base layer.  F.Cu is reserved for component-side jumpers that
    # bridge *over* B.Cu traces; defaulting to it would silently make every
    # hand-drawn wire a jumper, so it could never short against a routed trace.
    layer: str = "B.Cu"

    @property
    def start(self) -> tuple[int, int]:
        return self.path[0]

    @property
    def end(self) -> tuple[int, int]:
        return self.path[-1]

    @property
    def pad_count(self) -> int:
        return len(self.path)

    def passes_through(self, row: int, col: int) -> bool:
        return (row, col) in self.path
