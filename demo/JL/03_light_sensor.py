"""03 — Light Sensor (LDR + Transistor)

Voltage divider with LDR and fixed resistor drives the base
of an NPN transistor.  LED lights up when illuminated.

    VCC ─── LDR ──┬── R1 ── GND
                   │
                   B
            VCC ─ R2 ─ LED ─ C
                             E ── GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(12, 16)

# Sensor
pb.place_lib("LDR1", (0, 0), "LDR", "GL5528")
pb.place("R1", (0, 6), (0, 10), "10k")         # pull-down

# Transistor driver
pb.place_lib("Q1", (5, 6), "Transistor_NPN", "PN2222A")

# LED + current limiter
pb.place("R2", (3, 10), (3, 14), "330")
pb.place("D1", (5, 14), (6, 14), "red")

# Power connector
pb.place("J1", (10, 0), (10, 2), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "LDR1.1", "R2.1", net="VCC", color="red")
pb.connect("LDR1.2", "R1.1", "Q1.B", net="sense")
pb.connect("R1.2", "Q1.E", "J1.2", "D1.2", net="GND", color="black")
pb.connect("R2.2", "D1.1", net="led_a")
# Collector not directly connected to LED cathode here —
# LED is between VCC and collector
# Actually let's restructure: VCC → R2 → LED → Collector → GND
pb.connect("Q1.C", "D1.2", net="GND", color="black")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "03_light_sensor.svg"))
print(f"Exported → {out / '03_light_sensor.svg'}")
print(pb.info())
