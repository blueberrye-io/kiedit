#!/usr/bin/env python3
"""Demo: create a simple KiEdit project, save it, and export to KiCad.

This places an ATMega328P with a few passive components and wiring
on a generic perfboard, then exports to KiCad format.
"""

from pathlib import Path

from kiedit.core.model.component import Component, Rotation
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards import make_generic, load_builtin_board
from kiedit.core.library.components import get_component
from kiedit.persistence.project_io import save_project, load_project
from kiedit.export.kicad import export_kicad_project


def demo_generic_board():
    """Build a simple circuit on a generic perfboard."""
    print("=== Demo: Generic Perfboard ===\n")

    # Create a medium generic perfboard
    board = make_generic(24, 32, pitch_mm=2.54, name="MyPerfboard")
    project = Project(name="demo_blink", board=board)

    print(f"Board: {board.name} ({board.rows}x{board.cols}, {board.pitch_mm}mm pitch)")
    print(f"Physical size: {board.width_mm:.1f} x {board.height_mm:.1f} mm\n")

    # Place an ATMega328P
    atmega = get_component("ATMega328P-PU")
    u1 = Component(
        ref=project.next_ref("U"),
        comp_def=atmega,
        row=4, col=5,
        value="ATMega328P",
    )
    project.add_component(u1)
    print(f"Placed {u1.ref} ({u1.value}) at row={u1.row}, col={u1.col}")
    print(f"  Pins: {len(u1.comp_def.pins)}, positions:")
    for name, r, c in u1.pin_positions():
        print(f"    {name:15s} -> ({r}, {c})")

    # Place a decoupling cap near VCC (pin 7)
    cap = get_component("Capacitor_100nF")
    c1 = Component(
        ref=project.next_ref("C"),
        comp_def=cap,
        row=2, col=5,
        value="100nF",
    )
    project.add_component(c1)
    print(f"\nPlaced {c1.ref} ({c1.value}) at row={c1.row}, col={c1.col}")

    # Place an LED
    led = get_component("LED")
    d1 = Component(
        ref=project.next_ref("D"),
        comp_def=led,
        row=20, col=10,
        value="Red",
    )
    project.add_component(d1)
    print(f"Placed {d1.ref} (LED {d1.value}) at row={d1.row}, col={d1.col}")

    # Place a current limiting resistor for the LED
    res = get_component("Resistor")
    r1 = Component(
        ref=project.next_ref("R"),
        comp_def=res,
        row=20, col=14,
        value="330R",
    )
    project.add_component(r1)
    print(f"Placed {r1.ref} ({r1.value}) at row={r1.row}, col={r1.col}")

    # Wire: VCC from cap to ATMega VCC pin (pin 7 at row 10, col 5)
    vcc_wire = Wire(net="VCC", path=[(2, 5), (4 + 6, 5)])  # cap pin 1 to pin 7
    project.add_wire(vcc_wire)

    # Wire: GND from cap to ATMega GND (pin 8 at row 11, col 5)
    gnd_wire = Wire(net="GND", path=[(2, 7), (4 + 7, 5)])  # cap pin 2 area to pin 8
    project.add_wire(gnd_wire)

    # Wire: PB0 (pin 14) to LED anode through resistor
    # Pin 14 is at row 17, col 8 (right column of DIP, counting from bottom)
    sig_wire = Wire(net="LED_SIG", path=[(20, 14), (20, 11)])  # R1-pin1 to LED area
    project.add_wire(sig_wire)

    print(f"\nProject has {len(project.components)} components and {len(project.wires)} wires")

    # Save as .kiedit
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    save_path = output_dir / "demo_blink.kiedit"
    save_project(project, save_path)
    print(f"\nSaved project to {save_path}")

    # Reload to verify
    loaded = load_project(save_path)
    print(f"Reloaded: {loaded.name}, {len(loaded.components)} components, {len(loaded.wires)} wires")

    # Export to KiCad
    kicad_dir = export_kicad_project(project, output_dir)
    print(f"Exported KiCad project to {kicad_dir}/")
    for f in sorted(kicad_dir.iterdir()):
        print(f"  {f.name} ({f.stat().st_size} bytes)")


def demo_custom_board():
    """Load the ATMega328P dev board definition."""
    print("\n=== Demo: KiEdit ATMega328P Dev Board ===\n")

    board = load_builtin_board("atmega328p_dev")
    print(f"Board: {board.name}")
    print(f"SKU: {board.sku}")
    print(f"Size: {board.rows}x{board.cols} ({board.width_mm:.1f}x{board.height_mm:.1f}mm)")
    print(f"Zones:")
    for zone in board.zones:
        print(f"  {zone.name} ({zone.zone_type.value}): "
              f"{zone.rows}x{zone.cols} at ({zone.row_start},{zone.col_start})")
        if zone.fixed_components:
            for fc in zone.fixed_components:
                print(f"    Fixed: {fc['ref']} = {fc['component']}")
        if zone.pre_routes:
            for pr in zone.pre_routes:
                print(f"    Pre-route: {pr.net}")

    # User can place components in free zones
    project = Project(name="my_328p_project", board=board)
    led = get_component("LED")
    d1 = Component(ref="D1", comp_def=led, row=20, col=10, value="Green")
    project.add_component(d1)
    print(f"\nPlaced {d1.ref} in free zone at ({d1.row}, {d1.col})")
    print(f"Project: {len(project.components)} user components")


if __name__ == "__main__":
    demo_generic_board()
    demo_custom_board()
    print("\nDone!")
