"""Project model — a complete KiEdit design."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component
from kiedit.core.model.wire import Wire


@dataclass
class Project:
    """A KiEdit project: a board with placed components and wiring.

    This is the top-level object that gets saved/loaded and exported.
    """
    name: str
    board: Board
    components: list[Component] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)

    # Auto-incrementing counters for reference designators
    _ref_counters: dict[str, int] = field(default_factory=dict, repr=False)

    def next_ref(self, prefix: str) -> str:
        """Generate next reference designator, e.g., R1, R2, U1, ..."""
        count = self._ref_counters.get(prefix, 0) + 1
        self._ref_counters[prefix] = count
        return f"{prefix}{count}"

    def add_component(self, component: Component) -> Component:
        """Add a component to the project after validation."""
        # Check bounds
        for pin_name, r, c in component.pin_positions():
            if not self.board.in_bounds(r, c):
                raise ValueError(
                    f"Pin {pin_name} of {component.ref} at ({r},{c}) "
                    f"is outside board bounds"
                )
            if not self.board.is_free(r, c):
                raise ValueError(
                    f"Pin {pin_name} of {component.ref} at ({r},{c}) "
                    f"is in a fixed zone"
                )
        # Check overlap with existing components — body against body, so a
        # part cannot be tucked under an IC's package (the holes between a
        # DIP's pin rows carry no pin but are covered by the chip).
        body = set(component.body_holes())
        for existing in self.components:
            clash = body & set(existing.body_holes())
            if clash:
                r, c = min(clash)
                raise ValueError(
                    f"{component.ref} overlaps with {existing.ref} "
                    f"at hole ({r},{c})"
                )
        self.components.append(component)
        return component

    def add_wire(self, wire: Wire) -> Wire:
        """Add a wire to the project.

        The wire's endpoints record connection intent: any component pin
        sitting on an endpoint hole loses its no-connect flag (see
        ``mark_pin_connected``).
        """
        for r, c in wire.path:
            if not self.board.in_bounds(r, c):
                raise ValueError(f"Wire pad ({r},{c}) is outside board bounds")
        self.wires.append(wire)
        if wire.path:
            self.mark_pin_connected(*wire.path[0])
            self.mark_pin_connected(*wire.path[-1])
        return wire

    def mark_pin_connected(self, row: int, col: int) -> None:
        """Record that hole ``(row, col)`` is intended connected.

        Clears the no-connect flag on any component pin at that hole.  Once
        cleared it stays cleared, so a pin that is wired and later unwired
        reads as a dangling-pin error rather than an intentional open.
        """
        for comp in self.components:
            for name, r, c in comp.pin_positions():
                if (r, c) == (row, col):
                    comp.no_connect.discard(name)

    def remove_component(self, ref: str) -> Optional[Component]:
        """Remove a component by reference designator."""
        for i, comp in enumerate(self.components):
            if comp.ref == ref:
                return self.components.pop(i)
        return None

    def remove_wire(self, wire: Wire) -> bool:
        """Remove a wire from the project."""
        try:
            self.wires.remove(wire)
            return True
        except ValueError:
            return False

    def component_at(self, row: int, col: int) -> Optional[Component]:
        """Find the component occupying a grid position."""
        for comp in self.components:
            if comp.occupies(row, col):
                return comp
        return None

    def used_pads(self) -> set[tuple[int, int]]:
        """Collect all electrically active pad positions.

        Returns the set of (row, col) positions that are occupied by
        component pins or touched by wire paths.
        """
        pads: set[tuple[int, int]] = set()
        for comp in self.components:
            for _name, r, c in comp.pin_positions():
                pads.add((r, c))
        for wire in self.wires:
            for r, c in wire.path:
                pads.add((r, c))
        return pads

    def netlist(self):
        """Reconstruct the physical netlist from the layout geometry.

        Returns a :class:`kiedit.core.netlist.Netlist` — the union-find of
        electrically-connected holes cross-referenced with declared net names.
        Backbone for the rule checker and KiCad export.
        """
        from kiedit.core.netlist import build_netlist
        return build_netlist(self)
