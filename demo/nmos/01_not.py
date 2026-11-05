"""NMOS-Inverter mit einem BS170.

    +9V ──[R2 1k]──┬── OUT ──[R3 470]──|>|── GND
                   │                    D1
                 D │
    IN ── G ──[ Q1 BS170 ]
                 S │
                  GND

    IN = 0  ->  Q1 sperrt  ->  OUT high  ->  LED leuchtet
    IN = 1  ->  Q1 leitet  ->  OUT low   ->  LED aus
"""
from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(20, 24)

pb.place_lib("Q1", (10, 10), "MOSFET_N", "BS170")   # D=(10,10) G=(10,11) S=(10,12)
pb.place("SW1", (4, 4), (4, 6), "IN")
pb.place("R1", (6, 4), (6, 8), "10k")               # Pulldown
pb.place("R2", (8, 14), (8, 18), "1k")              # Arbeitswiderstand
pb.place("R3", (14, 14), (14, 18), "470")
pb.place("D1", (16, 16), (17, 16), "gruen")
pb.place("J1", (18, 2), (18, 4), "9V/GND")

pb.connect("J1.1", "SW1.1", "R2.1", net="VCC", color="red")
pb.connect("J1.2", "R1.2", "Q1.S", "D1.2", net="GND", color="black")
pb.connect("SW1.2", "R1.1", "Q1.G", net="IN", color="green")
pb.connect("R2.2", "Q1.D", "R3.1", net="OUT", color="blue")
pb.connect("R3.2", "D1.1", net="LED", color="orange")

pb.autoroute()
print(pb.info())
print("--- check ---")
print(pb.check())

out = Path("demo/nmos/output")
pb.export_svg(str(out / "01_not.svg"))
print("SVG ->", out / "01_not.svg")
