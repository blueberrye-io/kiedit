"""13 — Auto-Placement: Bauteile finden ihren Platz, dann verdrahten

Ein NE555-Blinker wird absichtlich *verstreut* platziert und nur über
Netzlabels (schematic-style) logisch verbunden — keine Positionen, keine
Drähte.  `autoplace()` rückt die Bauteile per Simulated Annealing zusammen
(HPWL minimieren) und verdrahtet anschließend neu — in einem Rutsch.

Das ergibt EIN kombiniertes Video: erst rütteln sich die Teile ein, dann
wachsen die Drähte.  ffmpeg nötig fürs mp4; HTML-Slides immer.
"""

import shutil
from pathlib import Path

from kiedit.core.placer import hpwl
from kiedit.ui.notebook import Perfboard

pb = Perfboard(20, 28)

# Centre IC stays put; everything else is flung into the corners.
pb.place_lib("U1", (8, 12), "NE555")
pb.place("R1", (0, 0), (0, 4), "10k")
pb.place("R2", (19, 1), (19, 5), "47k")
pb.place("C1", (0, 26), (0, 27), "10uF")
pb.place("C2", (19, 25), (19, 27), "10nF")
pb.place("J1", (10, 0), (12, 0), "PWR")   # J1.1 = VCC, J1.2 = GND

# Net labels = the schematic. No wires, no positions — just connectivity.
pb.net("VCC", "U1.VCC", "U1.RESET", "R1.1", "J1.1", color="red")
pb.net("GND", "U1.GND", "C1.2", "C2.2", "J1.2", color="black")
pb.net("DIS", "U1.DISCH", "R1.2", "R2.1", color="orange")
pb.net("THR", "U1.THRES", "U1.TRIG", "R2.2", "C1.1", color="green")
pb.net("CTRL", "U1.CTRL", "C2.1", color="purple")
pb.net("OUT", "U1.OUT", color="blue")   # single-pin: just a labelled output

before = hpwl(pb._place_nets())
pb.autoplace(fixed=["U1", "J1"], seed=2)   # IC + power connector pinned
after = hpwl(pb._place_nets())
print(f"HPWL {before:.0f} -> {after:.0f}  ({len(pb._place_trace)} settle frames)")
print(f"Routed {len(pb.project.wires)} wires")

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

html = pb.export_story(str(out / "13_autoplace.html"))
print(f"Slides → {html}")

if shutil.which("ffmpeg"):
    mp4 = pb.export_story_video(str(out / "13_autoplace.mp4"))
    print(f"Video  → {mp4}")
else:
    print("ffmpeg nicht gefunden — Video uebersprungen (brew install ffmpeg)")
