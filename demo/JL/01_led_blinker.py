"""01 — LED Blinker (NE555 Astable)

Classic astable multivibrator.  The NE555 generates a square wave
that blinks an LED.  f ≈ 1.44 / ((R1 + 2·R2) · C1).

    VCC ─── R1 ──┬── R2 ──┬── C1 ── GND
                 │        │
             DISCH    TRIG/THRES
                 VCC ── RESET
                 OUT ── R3 ── LED ── GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(20, 28)

# NE555 — centred
pb.place_lib("U1", (6, 10), "NE555")

# Timing: VCC → R1 → DISCH node → R2 → timing node → C1 → GND
pb.place("R1", (2, 13), (2, 17), "10k")
pb.place("R2", (4, 17), (4, 21), "47k")
pb.place("C1", (12, 21), (14, 21), "10uF", polarized=True)

# Output: OUT → R3 → LED → GND
pb.place("R3", (12, 0), (12, 4), "330")
pb.place("D1", (14, 4), (14, 5), "red")

# Power connector
pb.place("J1", (18, 0), (18, 2), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "R1.1", "U1.VCC", "U1.RESET", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "D1.2", "C1.2", net="GND", color="black")
pb.connect("U1.DISCH", "R1.2", "R2.1", net="disch")
pb.connect("U1.TRIG", "U1.THRES", "R2.2", "C1.1", net="timing")
pb.connect("U1.OUT", "R3.1", net="out")
pb.connect("R3.2", "D1.1", net="led")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "01_led_blinker.svg"))
print(f"Exported → {out / '01_led_blinker.svg'}")
print(pb.info())
