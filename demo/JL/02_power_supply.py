"""02 — 5V Power Supply (7805)

Simple regulated 5V supply from 7-12V input.
Input caps filter ripple, output cap stabilises the rail.

    VIN ─── C1 ─┬─ 7805 ─┬─ C2 ─── 5V OUT
                │  IN OUT │
                GND  GND  GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(10, 18)

# Voltage regulator
pb.place_lib("U1", (3, 7), "Regulator_7805")

# Input filter
pb.place("C1", (1, 3), (1, 5), "100nF")      # ceramic
pb.place("C2", (3, 3), (5, 3), "100uF", polarized=True)   # electrolytic

# Output filter
pb.place("C3", (1, 11), (1, 13), "100nF")
pb.place("C4", (3, 13), (5, 13), "10uF", polarized=True)

# Connectors
pb.place("J1", (7, 0), (7, 2), "VIN/GND")      # input
pb.place("J2", (7, 15), (7, 17), "5V/GND")      # output

# LED power indicator
pb.place("R1", (0, 13), (0, 17), "1k")
pb.place("D1", (2, 17), (3, 17), "green")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "C1.1", "C2.1", "U1.IN", net="VIN", color="red")
pb.connect("U1.OUT", "C3.1", "C4.1", "J2.1", "R1.1", net="5V", color="red")
pb.connect("J1.2", "C1.2", "C2.2", "U1.GND", "C3.2", "C4.2",
           "J2.2", "D1.2", net="GND", color="black")
pb.connect("R1.2", "D1.1", net="led")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "02_power_supply.svg"))
print(f"Exported → {out / '02_power_supply.svg'}")
print(pb.info())
