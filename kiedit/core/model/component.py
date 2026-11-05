"""Component model — definitions and placed instances."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Rotation(Enum):
    """Component rotation in 90-degree increments."""
    R0 = 0
    R90 = 90
    R180 = 180
    R270 = 270


@dataclass
class Pin:
    """A pin on a component definition.

    Position is relative to the component origin in grid units.
    """
    name: str
    row_offset: int  # Relative to component origin
    col_offset: int
    pin_number: str = ""  # e.g., "1", "2", "A1" — for KiCad mapping

    def rotated(self, rotation: Rotation) -> tuple[int, int]:
        """Return the offset after rotation."""
        r, c = self.row_offset, self.col_offset
        if rotation == Rotation.R0:
            return (r, c)
        elif rotation == Rotation.R90:
            return (-c, r)
        elif rotation == Rotation.R180:
            return (-r, -c)
        elif rotation == Rotation.R270:
            return (c, -r)


@dataclass
class ComponentDef:
    """A component definition from the library.

    Describes the physical shape: which grid positions the pins occupy
    relative to an origin, plus metadata for KiCad export.
    """
    name: str                  # e.g., "Resistor", "ATMega328P-PU"
    category: str = ""         # e.g., "passive", "mcu", "connector"
    pins: list[Pin] = field(default_factory=list)
    # KiCad mapping
    kicad_symbol: str = ""     # e.g., "Device:R"
    kicad_footprint: str = ""  # e.g., "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
    description: str = ""
    # Drawing hint: "dip" = IC seated across a breadboard channel (draws the
    # pin-1 notch); "" = plain body rectangle.
    body: str = ""

    @property
    def pin_count(self) -> int:
        return len(self.pins)

    def pin_by_name(self, name: str) -> Optional[Pin]:
        for pin in self.pins:
            if pin.name == name:
                return pin
        return None

    def pin_by_number(self, number: str) -> Optional[Pin]:
        for pin in self.pins:
            if pin.pin_number == number:
                return pin
        return None


@dataclass
class Component:
    """A placed component instance in a project.

    References a ComponentDef and has a position + rotation on the board.

    ``no_connect`` is the set of pin names intentionally left unconnected.
    A freshly placed component starts with *all* pins no-connect; a pin is
    removed from the set when it is wired up (see ``Project.mark_pin_connected``)
    and stays removed even if that connection is later deleted — so a pin that
    was once connected and is now dangling reads as an error, while a pin never
    touched reads as an intentional open.
    """
    ref: str              # Reference designator, e.g., "R1", "U1"
    comp_def: ComponentDef
    row: int              # Origin position on the board grid
    col: int
    rotation: Rotation = Rotation.R0
    value: str = ""       # e.g., "10k", "100nF", "ATMega328P"
    no_connect: Optional[set[str]] = None  # pin names intentionally left open

    def __post_init__(self):
        # Default: every pin starts intentionally unconnected.
        if self.no_connect is None:
            self.no_connect = {pin.name for pin in self.comp_def.pins}

    def pin_positions(self) -> list[tuple[str, int, int]]:
        """Return list of (pin_name, abs_row, abs_col) for all pins."""
        result = []
        for pin in self.comp_def.pins:
            dr, dc = pin.rotated(self.rotation)
            result.append((pin.name, self.row + dr, self.col + dc))
        return result

    def occupies(self, row: int, col: int) -> bool:
        """Check if a *pin* of this component sits on a grid position.

        Electrical occupancy — see :meth:`body_holes` for the mechanical
        footprint the part's body covers.
        """
        for _, pr, pc in self.pin_positions():
            if pr == row and pc == col:
                return True
        return False

    def body_holes(self, row: Optional[int] = None, col: Optional[int] = None,
                   rotation: Optional[Rotation] = None) -> list[tuple[int, int]]:
        """All holes the component's *body* covers.

        For a package with three or more pins this is the bounding box of the
        rotated pins, not just the pin holes: the holes between a DIP's two
        pin rows carry no pin, but the chip sits on them, so nothing else may
        be placed there.

        A two-pin part is a *line*, not a rectangle — an axial resistor lying
        along a row covers the holes between its leads, but a diagonally
        placed one (``place()`` accepts any two holes) covers neither corner
        of its bounding box.  So axis-aligned two-pin parts get the whole
        segment, and diagonal ones only their lead holes.

        Pass ``row``/``col``/``rotation`` to ask about a hypothetical
        placement (the placer probes moves this way); they default to where
        the component actually is.
        """
        row = self.row if row is None else row
        col = self.col if col is None else col
        rotation = self.rotation if rotation is None else rotation
        offsets = [pin.rotated(rotation) for pin in self.comp_def.pins]
        if not offsets:
            return []
        rs = [dr for dr, _dc in offsets]
        cs = [dc for _dr, dc in offsets]

        if len(offsets) == 2 and rs[0] != rs[1] and cs[0] != cs[1]:
            return [(row + dr, col + dc) for dr, dc in offsets]   # diagonal

        return [(row + dr, col + dc)
                for dr in range(min(rs), max(rs) + 1)
                for dc in range(min(cs), max(cs) + 1)]

    def body_covers(self, row: int, col: int) -> bool:
        """Whether the component's body covers a grid position."""
        return (row, col) in set(self.body_holes())
