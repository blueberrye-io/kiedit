"""11 — LED Lauflicht (CD4017 + Taster)

CD4017 Dekadenzaehler mit manuellem Takteingang.
3 LEDs leuchten nacheinander auf (Q0→Q1→Q2→repeat).
Q3 → RESET fuer 3-Schritt-Zyklus.

Frueher musste dieses Demo komplett von Hand verdrahtet werden, weil die
Q-Ausgaenge des CD4017 sich kreuzen und der alte Single-Pass-Router das
nicht aufloesen konnte.  Mit dem Negotiated-Congestion-Router (Rip-up &
Reroute + Jumper-Lage) wird es jetzt vollstaendig per autoroute() verdrahtet:
Kreuzungen werden bei Bedarf auf die Bauteilseite (F.Cu) ausgewichen.
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(22, 28)

# CD4017 — left of centre.  Pins (placed at row 4, col 10):
#   left col 10:  Q5 Q1 Q0 Q2 Q6 Q7 Q3 VSS   (rows 4..11)
#   right col 13: VDD RESET CLK CLK_INH CO Q9 Q4 Q8  (rows 4..11)
pb.place_lib("U1", (4, 10), "CD4017")

# Clock input: push button + pulldown resistor
pb.place("SW1", (0, 16), (0, 18), "CLK")
pb.place("R_PD", (2, 16), (2, 20), "10k")

# 3 LEDs with series resistors — bottom area
pb.place("RL0", (16, 6), (16, 8), "330")
pb.place("D0",  (18, 8), (18, 9), "red")
pb.place("RL1", (16, 14), (16, 16), "330")
pb.place("D1",  (18, 16), (18, 17), "red")
pb.place("RL2", (16, 22), (16, 24), "330")
pb.place("D2",  (18, 24), (18, 25), "red")

# Power input
pb.place("J1", (20, 0), (20, 2), "VCC/GND")

# ── Declare nets — let the autorouter wire them ─────────────────────

# Power
pb.connect("U1.VDD", "SW1.1", (20, 0), net="VCC", color="red")
pb.connect("U1.VSS", "U1.CLK_INH", (2, 20), (18, 9), (18, 17), (18, 25),
           (20, 2), net="GND", color="black")

# Clock: button → pulldown node → CD4017 CLK
pb.connect("SW1.2", (2, 16), "U1.CLK", net="CLK", color="green")

# Auto-reset after 3 steps: Q3 → RESET
pb.connect("U1.Q3", "U1.RESET", net="autoreset", color="orange")

# Q outputs → LED series resistors, resistors → LED anodes
pb.connect("U1.Q0", (16, 6), net="q0", color="blue")
pb.connect((16, 8), (18, 8), net="led0", color="blue")
pb.connect("U1.Q1", (16, 14), net="q1", color="blue")
pb.connect((16, 16), (18, 16), net="led1", color="blue")
pb.connect("U1.Q2", (16, 22), net="q2", color="blue")
pb.connect((16, 24), (18, 24), net="led2", color="blue")

pb.autoroute()

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "11_led_chaser.svg"))
print(f"Exported → {out / '11_led_chaser.svg'}")
print(pb.info())
