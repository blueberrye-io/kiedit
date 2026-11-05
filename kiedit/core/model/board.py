"""Board model — represents a physical perfboard with its grid and zones."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ZoneType(Enum):
    """Type of zone on a board."""
    FREE = "free"          # Standard perfboard area — user can place anything
    FIXED = "fixed"        # Pre-routed area — component positions are locked


@dataclass
class Pad:
    """A single pad (hole) on the perfboard grid.

    Coordinates are in grid units (not mm). Physical position is
    col * pitch_mm, row * pitch_mm.
    """
    row: int
    col: int
    net: Optional[str] = None  # Net name if part of a pre-route, else None

    @property
    def grid_pos(self) -> tuple[int, int]:
        return (self.row, self.col)

    def mm_pos(self, pitch_mm: float) -> tuple[float, float]:
        """Absolute position in mm."""
        return (self.col * pitch_mm, self.row * pitch_mm)


@dataclass
class PreRoute:
    """A pre-routed trace on a custom board (e.g., decoupling cap to VCC)."""
    net: str
    pads: list[tuple[int, int]]  # List of (row, col) grid positions connected


@dataclass
class Zone:
    """A rectangular zone on the board."""
    zone_type: ZoneType
    row_start: int
    col_start: int
    rows: int
    cols: int
    name: str = ""
    # For FIXED zones: pre-placed component references and traces
    fixed_components: list[dict] = field(default_factory=list)
    pre_routes: list[PreRoute] = field(default_factory=list)

    @property
    def row_end(self) -> int:
        return self.row_start + self.rows

    @property
    def col_end(self) -> int:
        return self.col_start + self.cols

    def contains(self, row: int, col: int) -> bool:
        return (self.row_start <= row < self.row_end
                and self.col_start <= col < self.col_end)


@dataclass
class Board:
    """A perfboard or breadboard definition.

    The board is a grid of pads. Zones define which areas are free for
    user placement and which are fixed (pre-routed).
    A board with no zones is entirely free (generic perfboard).

    For breadboards, gap_after_row / gap_mm model the DIP channel:
    rows 0..gap_after_row are the top half, rows gap_after_row+1..rows-1
    are the bottom half, with an extra physical gap between them.
    """
    name: str
    rows: int               # Number of rows in the grid
    cols: int               # Number of columns in the grid
    pitch_mm: float = 2.54  # Grid pitch in mm (2.54 = standard, 1.27 = half-pitch)
    zones: list[Zone] = field(default_factory=list)
    # Metadata for custom/sold boards
    sku: Optional[str] = None
    description: str = ""
    # Optional gap (e.g., breadboard DIP channel between rows e and f)
    gap_after_row: Optional[int] = None  # Gap sits after this row index
    gap_mm: float = 0.0                   # Extra mm beyond one pitch step
    # Further gaps, e.g. between a power rail and the terminal strips:
    # {row index: extra mm after that row}.  The DIP channel stays in
    # gap_after_row so code that looks for "the" channel keeps working.
    extra_gaps: dict[int, float] = field(default_factory=dict)
    # Display/address labels per row ("t+", "t-", "a" … "j", "b+", "b-").
    # None → letters a, b, c … (the classic breadboard / perfboard view).
    row_labels: Optional[list[str]] = None
    # Breadboard substrate: rows whose holes are joined *per column*
    # (the a–e / f–j terminal strips) …
    strip_groups: list[tuple[int, ...]] = field(default_factory=list)
    # … and rows joined *along the whole row* (power rails).
    bus_rows: tuple[int, ...] = ()

    @property
    def width_mm(self) -> float:
        return (self.cols - 1) * self.pitch_mm

    @property
    def height_mm(self) -> float:
        return self.pad_mm(self.rows - 1, 0)[1]

    @property
    def has_strips(self) -> bool:
        """True for breadboards: holes are joined by the substrate."""
        return self.gap_after_row is not None or bool(self.strip_groups) or bool(self.bus_rows)

    def gap_before(self, row: int) -> float:
        """Extra mm accumulated above ``row`` by all gaps."""
        extra = 0.0
        if self.gap_after_row is not None and row > self.gap_after_row:
            extra += self.gap_mm
        for after, mm in self.extra_gaps.items():
            if row > after:
                extra += mm
        return extra

    def pad_mm(self, row: int, col: int) -> tuple[float, float]:
        """Get the physical position of a pad in mm.

        Accounts for the DIP gap on breadboards (rows beyond gap_after_row
        are shifted by gap_mm) and for any extra gaps, e.g. around rails.
        """
        return (col * self.pitch_mm, row * self.pitch_mm + self.gap_before(row))

    def row_label(self, row: int) -> str:
        """Label of a row as used in addresses ("a", "t+", …)."""
        if self.row_labels is not None and 0 <= row < len(self.row_labels):
            return self.row_labels[row]
        return chr(ord("a") + row) if 0 <= row <= 25 else str(row)

    def in_bounds(self, row: int, col: int) -> bool:
        return 0 <= row < self.rows and 0 <= col < self.cols

    def zone_at(self, row: int, col: int) -> Optional[Zone]:
        """Return the zone containing this grid position, or None."""
        for zone in self.zones:
            if zone.contains(row, col):
                return zone
        return None

    def is_free(self, row: int, col: int) -> bool:
        """Check if a grid position is available for user placement."""
        zone = self.zone_at(row, col)
        return zone is None or zone.zone_type == ZoneType.FREE

    def all_pads(self) -> list[Pad]:
        """Generate all pads on the board."""
        return [Pad(row=r, col=c) for r in range(self.rows) for c in range(self.cols)]

    def connected_strip(self, row: int, col: int) -> frozenset[tuple[int, int]]:
        """Pads electrically connected to (row, col) by the board substrate.

        On a breadboard: all pads in the same column half (a-e or f-j),
        or the whole row for a power rail.
        On a perfboard: just the pad itself (no strips).
        """
        if row in self.bus_rows:
            return frozenset((row, c) for c in range(self.cols))
        for group in self.strip_groups:
            if row in group:
                return frozenset((r, col) for r in group)
        if self.strip_groups or self.gap_after_row is None:
            return frozenset(((row, col),))
        if row <= self.gap_after_row:
            return frozenset(
                (r, col) for r in range(self.gap_after_row + 1)
            )
        return frozenset(
            (r, col) for r in range(self.gap_after_row + 1, self.rows)
        )

    @classmethod
    def generic(cls, rows: int, cols: int, pitch_mm: float = 2.54,
                name: str = "") -> Board:
        """Factory for a plain generic perfboard."""
        if not name:
            name = f"Generic {rows}x{cols} ({pitch_mm}mm)"
        return cls(name=name, rows=rows, cols=cols, pitch_mm=pitch_mm)
