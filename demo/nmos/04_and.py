"""NMOS-AND = NAND + Inverter, drei BS170.

In NMOS-Logik sind NAND und NOR die natuerlichen Gatter -- sie invertieren
von Haus aus. AND entsteht erst, indem man einen Inverter dahinterhaengt.
Genau deshalb baut die Digitaltechnik ihre Welt aus NAND und NOR.

    Q1 + Q2 in Reihe -> NAND -> Q3 als Inverter -> OUT -> LED
"""
from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(26, 30)

pb.place_lib("Q2", (12, 6), "MOSFET_N", "BS170")
pb.place_lib("Q1", (16, 6), "MOSFET_N", "BS170")
pb.place_lib("Q3", (20, 16), "MOSFET_N", "BS170")
pb.place("SW1", (2, 2), (2, 4), "A")
pb.place("R1", (4, 2), (4, 6), "10k")
pb.place("SW2", (2, 18), (2, 20), "B")
pb.place("R2", (4, 18), (4, 22), "10k")
pb.place("R3", (8, 8), (8, 12), "1k")
pb.place("R5", (16, 20), (16, 24), "1k")
pb.place("R4", (22, 20), (22, 24), "470")
pb.place("D1", (24, 22), (24, 23), "gruen")
pb.place("J1", (24, 2), (24, 4), "9V/GND")

pb.connect("J1.1", "SW1.1", "SW2.1", "R3.1", "R5.1", net="VCC", color="red")
pb.connect("J1.2", "R1.2", "R2.2", "Q1.S", "Q3.S", "D1.2", net="GND", color="black")
pb.connect("SW1.2", "R1.1", "Q1.G", net="IN_A", color="green")
pb.connect("SW2.2", "R2.1", "Q2.G", net="IN_B", color="purple")
pb.connect("Q1.D", "Q2.S", net="MID", color="grey")
pb.connect("Q2.D", "R3.2", "Q3.G", net="NAND", color="brown")
pb.connect("Q3.D", "R5.2", "R4.1", net="OUT", color="blue")
pb.connect("R4.2", "D1.1", net="LED", color="orange")

pb.autoroute()
Path("output").mkdir(exist_ok=True)
pb.export_svg("output/04_and.svg")
print("check:", pb.check())
