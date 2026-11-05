"""05 — AND Gate Demo (74HCT08)

Two pushbuttons as inputs, LED shows the AND result.
Uses one of the four gates on the 74HCT08.
Unused inputs tied to GND (good practice).

    VCC ─ R_PU1 ─┬─ SW1 ─ GND     1A ──┐
                  1A                     ├─ 1Y ─ R3 ─ LED ─ GND
    VCC ─ R_PU2 ─┬─ SW2 ─ GND     1B ──┘
                  1B
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(28, 30)

# 74HCT08 quad AND gate — placed with room for routing
pb.place_lib("U1", (9, 12), "74HCT08")
# Left pins: 1A(9,12) 1B(10,12) 1Y(11,12) 2A(12,12) 2B(13,12) 2Y(14,12) GND(15,12)
# Right pins: 3Y(15,15) 3A(14,15) 3B(13,15) 4Y(12,15) 4A(11,15) 4B(10,15) VCC(9,15)

# Pull-up resistors + pushbuttons — above IC, left side
pb.place("R1", (2, 4), (2, 8), "10k")       # pull-up input A
pb.place("SW1", (4, 4), (4, 6), "A")        # pushbutton A → GND
pb.place("R2", (2, 16), (2, 20), "10k")     # pull-up input B
pb.place("SW2", (4, 18), (4, 20), "B")      # pushbutton B → GND

# Output LED — below IC
pb.place("R3", (20, 4), (20, 8), "330")
pb.place("D1", (22, 4), (23, 4), "green")

# Power connector — bottom, centre
pb.place("J1", (26, 12), (26, 14), "VCC/GND")

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VCC", "R1.1", "R2.1", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "SW1.2", "SW2.2", "D1.2", net="GND", color="black")

# Input A: pull-up → gate input, switch pulls low
pb.connect("R1.2", "SW1.1", "U1.1A", net="IN_A")
# Input B: same
pb.connect("R2.2", "SW2.1", "U1.1B", net="IN_B")
# Output: gate → resistor → LED
pb.connect("U1.1Y", "R3.1", net="OUT")
pb.connect("R3.2", "D1.1", net="led")

# Tie unused gate inputs low — keep them close to GND pin
pb.connect("U1.2A", "U1.2B", net="tie_lo1")
pb.connect("U1.3A", "U1.3B", net="tie_lo2")
pb.connect("U1.4A", "U1.4B", net="tie_lo3")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "05_and_gate_demo.svg"))
print(f"Exported → {out / '05_and_gate_demo.svg'}")
print(pb.info())
