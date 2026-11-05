"""07 — D Flip-Flop (74HCT74)

One flip-flop with pull-up resistors on CLK and D inputs.
Q and Q_N drive two LEDs.

    VCC ─ R_CLK ── 1CLK
    VCC ─ R_D   ── 1D

    1Q  ── R ── LED_Q
    1Q_N ── R ── LED_QN
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(28, 30)

# 74HCT74 dual D flip-flop
pb.place_lib("U1", (9, 12), "74HCT74")
# Left: 1CLR(9,12) 1D(10,12) 1CLK(11,12) 1PRE(12,12) 1Q(13,12) 1Q_N(14,12) GND(15,12)
# Right: 2Q_N(15,15) 2Q(14,15) 2PRE(13,15) 2CLK(12,15) 2D(11,15) 2CLR(10,15) VCC(9,15)

# Clock: pull-up resistor only (active-high)
pb.place("R1", (4, 4), (4, 8), "10k")

# Data: pull-up resistor only (active-high)
pb.place("R2", (4, 18), (4, 22), "10k")

# Q LED — below IC, left
pb.place("R3", (20, 4), (20, 8), "330")
pb.place("D1", (22, 4), (22, 5), "green")

# Q_N LED — below IC, right
pb.place("R4", (20, 18), (20, 22), "330")
pb.place("D2", (22, 18), (22, 19), "red")

# Power — bottom centre
pb.place("J1", (26, 12), (26, 14), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VCC", "R1.1", "R2.1", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "D1.2", "D2.2", net="GND", color="black")

pb.connect("R1.2", "U1.1CLK", net="CLK")
pb.connect("R2.2", "U1.1D", net="DATA")
pb.connect("U1.1Q", "R3.1", net="Q")
pb.connect("U1.1Q_N", "R4.1", net="Q_N")
pb.connect("R3.2", "D1.1", net="led_q")
pb.connect("R4.2", "D2.1", net="led_qn")

# Unused flip-flop 2: tie adjacent pairs on right side
pb.connect("U1.2CLR", "U1.2D", net="tie2a")
pb.connect("U1.2PRE", "U1.2CLK", net="tie2b")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "07_d_flipflop.svg"))
print(f"Exported → {out / '07_d_flipflop.svg'}")
print(pb.info())
