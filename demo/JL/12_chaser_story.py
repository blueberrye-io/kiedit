"""12 — Story-Export: das CD4017-Lauflicht Schritt für Schritt

Baut die Schaltung aus Demo 11 und exportiert den Aufbau als Story:
  - HTML-Slides (immer): Platzieren -> Verdrahten -> Rip-up/Reroute -> fertig
  - mp4-Video (wenn ffmpeg installiert ist): Segment-Pacing, erfolgreiche
    Routen wachsen langsam, Fehlversuche blitzen weg.

Das Video ist der eigentliche Punkt des Negotiated-Congestion-Routers:
erst durch Rip-up & Retry gibt es etwas zu erzaehlen.
"""

import shutil
from pathlib import Path

from kiedit.ui.notebook import Perfboard

pb = Perfboard(22, 28)

pb.place_lib("U1", (4, 10), "CD4017")
pb.place("SW1", (0, 16), (0, 18), "CLK")
pb.place("R_PD", (2, 16), (2, 20), "10k")
pb.place("RL0", (16, 6), (16, 8), "330")
pb.place("D0", (18, 8), (18, 9), "red")
pb.place("RL1", (16, 14), (16, 16), "330")
pb.place("D1", (18, 16), (18, 17), "red")
pb.place("RL2", (16, 22), (16, 24), "330")
pb.place("D2", (18, 24), (18, 25), "red")
pb.place("J1", (20, 0), (20, 2), "VCC/GND")

pb.connect("U1.VDD", "SW1.1", (20, 0), net="VCC", color="red")
pb.connect("U1.VSS", "U1.CLK_INH", (2, 20), (18, 9), (18, 17), (18, 25),
           (20, 2), net="GND", color="black")
pb.connect("SW1.2", (2, 16), "U1.CLK", net="CLK", color="green")
pb.connect("U1.Q3", "U1.RESET", net="autoreset", color="orange")
pb.connect("U1.Q0", (16, 6), net="q0", color="blue")
pb.connect((16, 8), (18, 8), net="led0", color="blue")
pb.connect("U1.Q1", (16, 14), net="q1", color="blue")
pb.connect((16, 16), (18, 16), net="led1", color="blue")
pb.connect("U1.Q2", (16, 22), net="q2", color="blue")
pb.connect((16, 24), (18, 24), net="led2", color="blue")

pb.autoroute()

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

# Manuelle Erklaerungen pro Step (Beispiel; Keys siehe BuildStep.key).
notes = {
    "place:U1": "Der CD4017 zaehlt Taktflanken und schaltet Q0..Q9 nacheinander.",
    "route:GND": "Masse sammelt alle Kathoden und den Taster-Pulldown ein.",
}

html = pb.export_story(str(out / "12_chaser_story.html"), notes=notes)
print(f"Slides → {html}")

if shutil.which("ffmpeg"):
    mp4 = pb.export_story_video(str(out / "12_chaser_story.mp4"), notes=notes)
    print(f"Video  → {mp4}")
else:
    print("ffmpeg nicht gefunden — Video uebersprungen (brew install ffmpeg)")
