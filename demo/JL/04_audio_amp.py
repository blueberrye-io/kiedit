"""04 — Audio Amplifier (LM386)

Minimal LM386 audio amplifier.  Gain ≈ 20 (default, no gain cap).
Drives a small 8-ohm speaker from a line-level input.

    IN+ ─── C1 ──┐
                  LM386
    OUT ── C2 ──┬── Speaker
                R1 (Zobel)
                C3
                GND
"""

from pathlib import Path
from kiedit.ui.notebook import Perfboard

pb = Perfboard(24, 34)

# LM386 — IC in the centre with lots of room
pb.place_lib("U1", (8, 14), "LM386")
# Pins: GAIN1(8,14) IN-(9,14) IN+(10,14) GND(11,14) OUT(11,17) VS(10,17) BYPASS(9,17) GAIN2(8,17)

# Input coupling cap — left side, above IC, near IN+ (10,14)
pb.place("C1", (5, 8), (5, 10), "10uF", polarized=True)

# Potentiometer for volume — far left
pb.place_lib("POT1", (5, 2), "Potentiometer", "10k")

# Output coupling cap — right of OUT pin (11,17)
pb.place("C2", (5, 22), (5, 24), "220uF", polarized=True)

# Zobel network (stability) — bottom right, well below IC
pb.place("R1", (18, 22), (18, 26), "10")
pb.place("C3", (20, 26), (20, 28), "47nF")

# Bypass cap on pin 7 (9,17) — below IC right side
pb.place("C4", (15, 20), (15, 22), "10uF", polarized=True)

# Power decoupling — top right area
pb.place("C5", (2, 24), (2, 26), "100nF")

# Connectors — bottom edges, well separated
pb.place("J1", (22, 0), (22, 2), "VCC/GND")   # power — bottom left
pb.place("J2", (22, 30), (22, 32), "SPK+/SPK-")  # speaker — bottom right

# ── Nets ──────────────────────────────────────────────────────────

pb.connect("J1.1", "U1.VS", "C5.1", net="VCC", color="red")
pb.connect("J1.2", "U1.GND", "C5.2", "C3.2", "J2.2",
           "POT1.1", "U1.IN-", "C4.2", net="GND", color="black")
pb.connect("POT1.W", "C1.1", net="input")
pb.connect("C1.2", "U1.IN+", net="in_ac")
pb.connect("U1.OUT", "C2.1", "R1.1", net="amp_out")
pb.connect("C2.2", "J2.1", net="spk")
pb.connect("R1.2", "C3.1", net="zobel")
pb.connect("U1.BYPASS", "C4.1", net="bypass")

pb.autoroute()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)
pb.export_svg(str(out / "04_audio_amp.svg"))
print(f"Exported → {out / '04_audio_amp.svg'}")
print(pb.info())
