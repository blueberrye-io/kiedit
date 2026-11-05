"""09 — DC Motor Driver (MOSFET + Flyback Diode)

N-channel MOSFET switches a DC motor.  A flyback diode protects
against back-EMF.  Potentiometer provides 555-based PWM (simplified:
just on/off via pushbutton here).

    VCC_MOTOR ─┬─ Motor ─┬─ MOSFET Drain
               │         │
               └─ Diode ─┘  (flyback, reverse-biased)
                             MOSFET Gate ← R_gate ← Switch
                             MOSFET Source ← GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(14, 18)

# MOSFET
pb.place_lib("Q1", (5, 8), "MOSFET_N", "BS170")

# Flyback diode (anode at drain/motor-, cathode at motor+/VCC)
pb.place_lib("D1", (3, 12), "Diode", "1N4007")

# Gate resistor + pushbutton
pb.place("R1", (3, 2), (3, 6), "10k")        # gate pull-down
pb.place("SW1", (1, 0), (1, 2), "ON")

# Motor connector
pb.place("J_MOT", (0, 12), (0, 14), "M+/M-")

# Power
pb.place("J1", (12, 0), (12, 2), "VCC/GND")

# Gate pull-down
pb.place("R2", (7, 4), (7, 8), "10k")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "J_MOT.1", "D1.K", "SW1.1", net="VCC", color="red")
pb.connect("J1.2", "Q1.S", "R1.1", "R2.2", net="GND", color="black")

# Motor to MOSFET drain
pb.connect("J_MOT.2", "D1.A", "Q1.D", net="motor")

# Gate drive
pb.connect("SW1.2", "R1.2", net="gate_sw")
pb.connect("R1.2", "R2.1", "Q1.G", net="gate")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "09_motor_driver.svg"))
print(f"Exported → {out / '09_motor_driver.svg'}")
print(pb.info())
