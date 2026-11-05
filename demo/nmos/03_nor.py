"""NMOS-NOR mit zwei BS170 parallel.

    +9V ──[R3 1k]──┬── OUT ──[R4 470]──|>|── GND
                   ├──────────┐
                   │ D        │ D
    IN_A ── G ──[ Q1 ]  IN_B ─┤ Q2 ]
                   │ S        │ S
                  GND        GND

    Schon EIN high-Eingang zieht OUT auf Masse -> LED aus. Das ist NOR.
"""
from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(22, 28)

pb.place_lib("Q1", (10, 6), "MOSFET_N", "BS170")
pb.place_lib("Q2", (14, 6), "MOSFET_N", "BS170")
pb.place("SW1", (4, 2), (4, 4), "A")
pb.place("R1", (6, 2), (6, 6), "10k")
pb.place("SW2", (4, 18), (4, 20), "B")
pb.place("R2", (6, 18), (6, 22), "10k")
pb.place("R3", (2, 10), (2, 14), "1k")
pb.place("R4", (18, 12), (18, 16), "470")
pb.place("D1", (20, 18), (20, 19), "gruen")
pb.place("J1", (20, 2), (20, 4), "9V/GND")

pb.connect("J1.1", "SW1.1", "SW2.1", "R3.1", net="VCC", color="red")
pb.connect("J1.2", "R1.2", "R2.2", "Q1.S", "Q2.S", "D1.2", net="GND", color="black")
pb.connect("SW1.2", "R1.1", "Q1.G", net="IN_A", color="green")
pb.connect("SW2.2", "R2.1", "Q2.G", net="IN_B", color="purple")
pb.connect("Q1.D", "Q2.D", "R3.2", "R4.1", net="OUT", color="blue")
pb.connect("R4.2", "D1.1", net="LED", color="orange")

pb.autoroute()
Path("output").mkdir(exist_ok=True)
pb.export_svg("output/03_nor.svg")
print(pb.info())
print("check:", pb.check())
