"""06 — XOR Gate (74HCT86) — "Controlled Inverter"

XOR as a programmable inverter: one input is data, the other
selects normal or inverted output.  Two LEDs show both states.

    VCC ─ R_PU ─┬─ SW_DATA ─ GND      DATA ──┐
                DATA                          ├─ OUT
    VCC ─ R_INV ─┬─ SW_INV ─ GND      INV  ──┘
                 INV
                                       OUT ── R ── LED_OUT
                                       DATA ─ R ── LED_IN
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(28, 30)

# 74HCT86 quad XOR — centred with room for routing
pb.place_lib("U1", (9, 12), "74HCT86")
# Left: 1A(9,12) 1B(10,12) 1Y(11,12) 2A(12,12) 2B(13,12) 2Y(14,12) GND(15,12)
# Right: 3Y(15,15) 3A(14,15) 3B(13,15) 4Y(12,15) 4A(11,15) 4B(10,15) VCC(9,15)

# Data input — left side, close to IC input pin
pb.place("R1", (4, 4), (4, 8), "10k")
pb.place("SW1", (6, 4), (6, 6), "DATA")

# Invert control — right side, close to VCC
pb.place("R2", (4, 20), (4, 24), "10k")
pb.place("SW2", (6, 22), (6, 24), "INV")

# Output LED — below IC, left side
pb.place("R3", (20, 4), (20, 8), "330")
pb.place("D1", (22, 4), (22, 5), "yellow")

# Input mirror LED — close to IC, below
pb.place("R4", (18, 8), (18, 12), "330")
pb.place("D2", (20, 12), (20, 13), "green")

# Power — bottom centre
pb.place("J1", (26, 12), (26, 14), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VCC", "R1.1", "R2.1", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "SW1.2", "SW2.2",
           "D1.2", "D2.2", net="GND", color="black")

pb.connect("R1.2", "SW1.1", "U1.1A", "R4.1", net="DATA")
pb.connect("R2.2", "SW2.1", "U1.1B", net="INV")
pb.connect("U1.1Y", "R3.1", net="OUT")
pb.connect("R3.2", "D1.1", net="led_out")
pb.connect("R4.2", "D2.1", net="led_in")

# Tie unused gates (separate nets to avoid routing congestion)
pb.connect("U1.2A", "U1.2B", net="tie_lo1")
pb.connect("U1.3A", "U1.3B", net="tie_lo2")
pb.connect("U1.4A", "U1.4B", net="tie_lo3")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "06_xor_logic.svg"))
print(f"Exported → {out / '06_xor_logic.svg'}")
print(pb.info())
