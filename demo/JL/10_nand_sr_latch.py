"""10 — SR Latch from NAND Gates (74HCT00)

Cross-coupled NAND gates form a Set-Reset latch.
Two pushbuttons for Set and Reset, two LEDs show Q and Q_N.
Classic digital building block from discrete gates.

    VCC ─ R_S ─┬─ SW_S ─ GND     S_N ─┐
               S_N                     ├─ Q  ── R ── LED_Q
                                  Q_N ─┤
    VCC ─ R_R ─┬─ SW_R ─ GND     R_N ─┤
               R_N                     ├─ Q_N ── R ── LED_QN
                                  Q ───┘
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(28, 30)

# 74HCT00 quad NAND — centred
pb.place_lib("U1", (9, 12), "74HCT00")
# Left: 1A(9,12) 1B(10,12) 1Y(11,12) 2A(12,12) 2B(13,12) 2Y(14,12) GND(15,12)
# Right: 3Y(15,15) 3A(14,15) 3B(13,15) 4Y(12,15) 4A(11,15) 4B(10,15) VCC(9,15)

# Set pull-up — above IC, left side
pb.place("R_S", (4, 4), (4, 8), "10k")

# Reset pull-up — above IC, right side
pb.place("R_R", (4, 18), (4, 22), "10k")

# Q LED — below IC, moderately close
pb.place("R3", (20, 4), (20, 8), "330")
pb.place("D_Q", (22, 8), (22, 9), "green")

# Q_N LED — below IC, moderately close
pb.place("R4", (20, 18), (20, 22), "330")
pb.place("D_QN", (22, 18), (22, 19), "red")

# Power — bottom centre
pb.place("J1", (26, 12), (26, 14), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VCC", "R_S.1", "R_R.1", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "D_Q.2", "D_QN.2", net="GND", color="black")

# Gate 1: NAND(S_N, Q_N) → Q   (Q also feeds back to gate 2A)
pb.connect("R_S.2", "U1.1A", net="S_N")
pb.connect("U1.1Y", "R3.1", net="Q_out")
pb.connect("U1.1Y", "U1.2A", net="Q_out")
pb.connect("R3.2", "D_Q.1", net="led_q")

# Gate 2: NAND(R_N, Q) → Q_N   (Q_N also feeds back to gate 1B)
pb.connect("R_R.2", "U1.2B", net="R_N")
pb.connect("U1.2Y", "R4.1", net="QN_out")
pb.connect("U1.2Y", "U1.1B", net="QN_out")
pb.connect("R4.2", "D_QN.1", net="led_qn")

# Tie unused gates (separate nets)
pb.connect("U1.3A", "U1.3B", net="tie_lo1")
pb.connect("U1.4A", "U1.4B", net="tie_lo2")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "10_nand_sr_latch.svg"))
print(f"Exported → {out / '10_nand_sr_latch.svg'}")
print(pb.info())
