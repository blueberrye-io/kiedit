"""08 — Shift Register Demo (74HC595)

74HC595 serial-in / parallel-out shift register with 2 LED outputs.
Pull-down resistors on SER and SRCLK/RCLK inputs.

    SER   ← R_D (pull-down)
    SRCLK ← R_C (pull-down)
    RCLK  ← R_C (wired to shift clock)
    OE    ← GND (always enabled)
    SRCLR ← VCC (never clear)

    QA, QB → R → LED → GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(28, 30)

# 74HC595 — centred with room
pb.place_lib("U1", (4, 12), "74HC595")
# Left: QB(4,12) QC(5,12) QD(6,12) QE(7,12) QF(8,12) QG(9,12) QH(10,12) GND(11,12)
# Right: QH'(11,15) SRCLR(10,15) SRCLK(9,15) RCLK(8,15) OE(7,15) SER(6,15) QA(5,15) VCC(4,15)

# Data pull-down resistor — close to SER (6,15)
pb.place("R_D", (2, 18), (2, 22), "10k")

# Clock pull-down resistor — close to SRCLK (9,15)
pb.place("R_C", (2, 4), (2, 8), "10k")

# 2 LEDs — QA LED to the right of IC, QB LED to the left
pb.place("R1", (5, 20), (5, 24), "330")
pb.place("D1", (5, 26), (5, 27), "red")
pb.place("R2", (4, 4), (4, 8), "330")
pb.place("D2", (4, 2), (4, 3), "red")

# Power — bottom
pb.place("J1", (26, 12), (26, 14), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VCC", "U1.SRCLR", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "U1.OE",
           "D1.2", "D2.2", net="GND", color="black")

# Data input
pb.connect("R_D.2", "U1.SER", net="SER")

# Clock
pb.connect("R_C.2", "U1.SRCLK", "U1.RCLK", net="CLK")

# Outputs QA → R1 → D1 (right of IC), QB → R2 → D2 (left of IC)
pb.connect("U1.QA", "R1.1", net="Q0")
pb.connect("R1.2", "D1.1", net="led0")
pb.connect("U1.QB", "R2.1", net="Q1")
pb.connect("R2.2", "D2.1", net="led1")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "08_shift_register_leds.svg"))
print(f"Exported → {out / '08_shift_register_leds.svg'}")
print(pb.info())
