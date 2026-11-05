"""NMOS-NAND mit zwei BS170 in Reihe.

    +9V ──[R3 1k]──┬── OUT ──[R4 470]──|>|── GND
                   │ D
    IN_B ── G ──[ Q2 ]
                   │ S
                   ├── MID
                   │ D
    IN_A ── G ──[ Q1 ]
                   │ S
                  GND

    Nur wenn BEIDE Eingaenge high sind, leiten beide Transistoren und
    ziehen OUT auf Masse -> LED aus. Sonst leuchtet sie. Das ist NAND.
"""
from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(22, 28)

pb.place_lib("Q2", (8, 8), "MOSFET_N", "BS170")     # oben  D G S
pb.place_lib("Q1", (12, 8), "MOSFET_N", "BS170")    # unten D G S
pb.place("SW1", (4, 2), (4, 4), "A")
pb.place("R1", (6, 2), (6, 6), "10k")
pb.place("SW2", (4, 18), (4, 20), "B")
pb.place("R2", (6, 18), (6, 22), "10k")
pb.place("R3", (2, 10), (2, 14), "1k")
pb.place("R4", (16, 14), (16, 18), "470")
pb.place("D1", (18, 16), (19, 16), "gruen")
pb.place("J1", (20, 2), (20, 4), "9V/GND")

pb.connect("J1.1", "SW1.1", "SW2.1", "R3.1", net="VCC", color="red")
pb.connect("J1.2", "R1.2", "R2.2", "Q1.S", "D1.2", net="GND", color="black")
pb.connect("SW1.2", "R1.1", "Q1.G", net="IN_A", color="green")
pb.connect("SW2.2", "R2.1", "Q2.G", net="IN_B", color="purple")
pb.connect("Q1.D", "Q2.S", net="MID", color="grey")
pb.connect("Q2.D", "R3.2", "R4.1", net="OUT", color="blue")
pb.connect("R4.2", "D1.1", net="LED", color="orange")

pb.autoroute()
Path("output").mkdir(exist_ok=True)
pb.export_svg("output/02_nand.svg")
print(pb.info())
print("check:", pb.check())
