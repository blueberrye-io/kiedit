"""Baut alle fuenf Gatter und exportiert SVG, KiCad-Projekt, Story und Video."""
import importlib.util, shutil, sys, time
from pathlib import Path
from kiedit.export.kicad import export_kicad_project

HIER = Path(__file__).parent
OUT  = HIER / "output"; OUT.mkdir(exist_ok=True)
NUR_VIDEO = {"02_nand", "04_and"}          # Video nur fuer diese beiden

NOTES = {
 "route:GND": "Masse zuerst: sie sammelt Quellen, Pulldowns, LED-Kathode und Klemme ein.",
 "route:OUT": "Der Ausgangsknoten haengt am Arbeitswiderstand -- hier entsteht der Pegel.",
 "route:MID": "Der Mittelknoten zwischen den beiden gestapelten BS170.",
}

for f in sorted(HIER.glob("0*.py")):
    name = f.stem
    spec = importlib.util.spec_from_file_location(name, f)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    pb = mod.pb
    pb.export_svg(str(OUT / f"{name}.svg"))
    kdir = OUT / "kicad" / name; kdir.mkdir(parents=True, exist_ok=True)
    export_kicad_project(pb.project, kdir)
    pb.export_story(str(OUT / f"{name}_story.html"), notes=NOTES)
    zeile = f"{name}: SVG, KiCad, Story"
    if name in NUR_VIDEO and shutil.which("ffmpeg"):
        t0 = time.time()
        pb.export_story_video(str(OUT / f"{name}.mp4"), notes=NOTES)
        zeile += f", Video ({time.time()-t0:.0f} s)"
    print(zeile)
