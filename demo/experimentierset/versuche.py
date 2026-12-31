"""Die 13 Versuche des Experimentiersets „Transistor und Analogtechnik“.

Je Versuch: Bauteile stecken, Netze nennen, der Router legt die Drahtbrücken.
Quelle der Schaltungen: die Versuchsseiten auf electronobotics.de.
Gerechnet und geprüft gegen die Netzliste, NICHT aufgebaut.

    PYTHONPATH=. .venv/bin/python demo/experimentierset/versuche.py           # Bilder + .kiedit
    PYTHONPATH=. .venv/bin/python demo/experimentierset/versuche.py --video 1  # dazu ein Hochformat-Video

Annahmen wie im Kit: Schienen oben und unten tragen dieselben 5 V, Taster und
ICs sitzen über dem Mittelgraben, Transistoren mit der flachen Seite nach
unten (zum Leser), Kerbe der ICs links.
"""
from __future__ import annotations

import sys
from pathlib import Path

from kiedit.persistence.project_io import load_project, save_project
from kiedit.ui.notebook import Breadboard

OUT = Path(__file__).parent / "output"
PLUS, GND = "+5V", "GND"
FARBEN = {PLUS: "red", GND: "black", "+9V": "orange"}
REIHUM = ["green", "blue", "purple", "brown", "#00897b", "#c2185b", "#5d4037", "#7cb342"]
VERSUCHE = {}


def versuch(nr, titel):
    def merken(f):
        VERSUCHE[nr] = (titel, f)
        return f
    return merken


class Brett(Breadboard):
    """Steckbrett MB102 mit den Bauteilen des Kits und einer Sollnetzliste."""

    def __init__(self, titel):
        super().__init__("full", rails=True)
        self.project.name = titel
        self.soll: dict[str, tuple] = {}

    def npn(self, ref, spalte, wert="BC547"):          # C B E von links
        return self.place_lib(ref, f"g{spalte + 2}", "Transistor_NPN", wert, "R180")

    def pnp(self, ref, reihe, spalte):                 # C B E von links
        return self.place_lib(ref, f"{reihe}{spalte + 2}", "Transistor_PNP", "BC557", "R180")

    def nmos(self, ref, spalte):                       # S G D von links
        return self.place_lib(ref, f"g{spalte + 2}", "MOSFET_N", "2N7000", "R180")

    def taster(self, ref, spalte):
        return self.place_lib(ref, f"e{spalte}", "Pushbutton_4", "Taster")

    def led(self, ref, a, k, farbe="rot"):
        return self.place(ref, a, k, f"LED {farbe}", pins=("A", "K"))

    def diode(self, ref, a, k):
        return self.place(ref, a, k, "1N4148", pins=("A", "K"))

    def foto(self, ref, e, c):
        return self.place(ref, e, c, "SFH 300", pins=("E", "C"))

    def poti(self, ref, addr):
        return self.place_lib(ref, addr, "Potentiometer", "50k")

    def netze(self, **netze):
        """Sollnetzliste; ``P`` und ``M`` stehen für +5 V und Masse."""
        bunt = iter(REIHUM * 4)
        # Wie in Lektion 1: rot mit rot und blau mit blau verbinden.
        self.wire("t+1", "b+1", color="red", net=PLUS)
        self.wire("t-2", "b-2", color="black", net=GND)
        for name, beine in netze.items():
            name = {"P": PLUS, "M": GND, "V9": "+9V"}.get(name, name)
            beine = tuple(beine.split())
            # Beide Schienen gehören zum Soll, sonst fiele ein fehlender
            # Draht zur Versorgung nicht auf.
            beine += {PLUS: ("t+1", "b+1"), GND: ("t-2", "b-2")}.get(name, ())
            self.soll[name] = beine
            if len(beine) > 1:
                self.connect(*beine, net=name,
                             color=FARBEN.get(name) or next(bunt))
        self.autoroute()
        self.rail_color("t-", "black").rail_color("b-", "black")
        return self


def pruefe(b: Brett) -> list[str]:
    """Vergleicht die gesteckte Schaltung mit der Sollnetzliste."""
    nl, fehler = b.project.netlist(), []
    zugeordnet = {}
    for name, beine in b.soll.items():
        netze = {id(nl.net_at(*b._resolve(p))) for p in beine}
        if len(netze) != 1:
            fehler.append(f"{name}: nicht durchgehend verbunden")
        for n in netze:
            if n in zugeordnet:
                fehler.append(f"{name} hängt mit {zugeordnet[n]} zusammen")
            zugeordnet[n] = name
    # Beine, die in keinem Sollnetz stehen, dürfen nirgends anhängen
    genannt = {b._resolve(p) for beine in b.soll.values() for p in beine}
    innen = {"1b": "1", "2b": "2", "1": "1b", "2": "2b"}
    for comp in b.project.components:
        orte = {n: (r, c) for n, r, c in comp.pin_positions()}
        for bein, ort in orte.items():
            if ort in genannt:
                continue
            if comp.comp_def.name == "Pushbutton_4" and orte[innen[bein]] not in genannt:
                fehler.append(f"{comp.ref}: Seite {bein} nicht angeschlossen")
            if id(nl.net_at(*ort)) in zugeordnet:
                fehler.append(f"{comp.ref}.{bein} hängt ungewollt an "
                              f"{zugeordnet[id(nl.net_at(*ort))]}")
    return fehler + [f"Kurzschluss {n.name}" for n in nl.shorts()]


# ── Versuche ─────────────────────────────────────────────────────────


@versuch("01", "Der Transistor als Schalter")
def v01(b):
    b.npn("Q1", 7)
    b.place("R1", "t+7", "c7", "470")
    b.led("D1", "e7", "f7")
    b.place("R2", "i8", "i13", "10k")
    b.taster("S1", 13)
    b.netze(P="R1.1 S1.2b", M="Q1.E", Lampe="R1.2 D1.A", C="D1.K Q1.C",
            B="R2.1 Q1.B", Taste="R2.2 S1.1b")


@versuch("02", "Stromverstärkung messen")
def v02(b):
    b.npn("Q1", 7)
    b.place("R1", "t+7", "c7", "470")
    b.led("D1", "e7", "f7")
    b.place("R2", "i8", "i14", "100k")
    b.poti("P1", "g13")
    b.netze(P="R1.1 P1.1", M="Q1.E P1.3", Lampe="R1.2 D1.A", C="D1.K Q1.C",
            B="R2.1 Q1.B", Schleifer="R2.2 P1.W")


@versuch("03", "Berührungssensor")
def v03(b):
    b.npn("Q1", 5)
    b.npn("Q2", 10)
    b.place("R1", "t+10", "c10", "470")
    b.led("D1", "e10", "f10")
    b.place("R2", "t+3", "c3", "100k")
    b.netze(P="R1.1 R2.1", M="Q2.E", Lampe="R1.2 D1.A", C="D1.K Q1.C Q2.C",
            Mitte="Q1.E Q2.B", F1="R2.2", F2="Q1.B")
    b.note("e3", "Fühler 1", "#00897b").note("j6", "Fühler 2", "#00897b")


@versuch("04", "PNP: der Schalter auf der Plusseite")
def v04(b):
    b.pnp("Q1", "c", 7)
    b.place("R1", "e7", "h7", "470")
    b.led("D1", "j7", "b-7")
    b.place("R2", "b8", "b13", "10k")
    b.taster("S1", 13)
    b.netze(P="Q1.E", M="D1.K S1.2", C="Q1.C R1.1", Lampe="R1.2 D1.A",
            B="Q1.B R2.1", Taste="R2.2 S1.1")


@versuch("05b", "MOSFET: die Schwelle suchen")
def v05b(b):
    b.nmos("Q1", 7)
    b.place("R1", "t+9", "c9", "470")
    b.led("D1", "e9", "f9")
    b.place("R2", "i8", "i14", "100k")
    b.poti("P1", "g13")
    b.netze(P="R1.1 P1.1", M="Q1.S P1.3", Lampe="R1.2 D1.A", D="D1.K Q1.D",
            G="R2.1 Q1.G", Schleifer="R2.2 P1.W")


@versuch("05c", "MOSFET: der Nachlaufschalter")
def v05c(b):
    b.nmos("Q1", 7)
    b.place("R1", "t+9", "c9", "470")
    b.led("D1", "e9", "f9")
    b.place("C1", "j8", "b-8", "4,7 µF")
    b.place("R2", "i8", "i4", "1M")
    b.taster("S1", 13)
    b.netze(P="R1.1 S1.2b", M="Q1.S C1.2 R2.2", Lampe="R1.2 D1.A",
            D="D1.K Q1.D", G="Q1.G C1.1 R2.1 S1.1b")


@versuch("06", "Wechselblinker")
def v06(b):
    b.npn("Q1", 8)
    b.npn("Q2", 21)
    b.place("R1", "t+8", "c8", "470")
    b.led("D1", "e8", "f8", "rot")
    b.place("R2", "t+21", "c21", "470")
    b.led("D2", "e21", "f21", "grün")
    b.place("R3", "t+11", "c11", "100k")
    b.place("R4", "t+18", "c18", "100k")
    b.place("C1", "h13", "h14", "10 µF", polarized=True)
    b.place("C2", "h17", "h16", "10 µF", polarized=True)
    b.netze(P="R1.1 R2.1 R3.1 R4.1", M="Q1.E Q2.E",
            L1="R1.2 D1.A", L2="R2.2 D2.A",
            C_links="D1.K Q1.C C1.+", C_rechts="D2.K Q2.C C2.+",
            B_links="R3.2 Q1.B C2.-", B_rechts="R4.2 Q2.B C1.-")


def _nicht(b):
    b.npn("Q1", 7)
    b.place("R1", "t+7", "c7", "1k")
    b.place("R2", "i7", "i3", "470")
    b.led("D1", "j3", "b-3")
    b.place("R3", "i8", "i13", "10k")
    b.taster("S1", 13)


@versuch("07a", "NICHT aus einem Transistor")
def v07a(b):
    _nicht(b)
    b.netze(P="R1.1 S1.2b", M="Q1.E D1.K", Aus="R1.2 Q1.C R2.1",
            Lampe="R2.2 D1.A", B="Q1.B R3.1", Taste="R3.2 S1.1b")


@versuch("07b", "NAND aus zwei Transistoren")
def v07b(b):
    _nicht(b)
    b.npn("Q2", 18)
    b.place("R4", "i19", "i24", "10k")
    b.taster("S2", 24)
    b.netze(P="R1.1 S1.2b S2.2b", M="Q2.E D1.K", Aus="R1.2 Q1.C R2.1",
            Lampe="R2.2 D1.A", Mitte="Q1.E Q2.C", BA="Q1.B R3.1", BB="Q2.B R4.1",
            A="R3.2 S1.1b", B="R4.2 S2.1b")


@versuch("08", "Konstantstromquelle")
def v08(b):
    b.npn("Q1", 7)
    b.led("D3", "e7", "f7")
    b.place("R1", "b7", "b12", "10k")
    b.diode("D1", "h8", "h13")
    b.diode("D2", "i13", "i18")
    b.place("R2", "j9", "j5", "220")
    b.netze(P="R1.1 D3.A", M="R2.2 D2.K", C="D3.K Q1.C",
            B="R1.2 Q1.B D1.A", Zwischen="D1.K D2.A", E="Q1.E R2.1")
    b.note("c7", "Versorgungsreihe", "#fb8c00")


def _sensor(b):
    b.place("R1", "t+3", "c3", "1k")
    b.poti("P1", "g3")
    b.foto("Q1", "h7", "h8")
    return dict(Ober="R1.2 P1.1", K="P1.W Q1.C")


@versuch("09a", "Dämmerungsschalter mit Transistor")
def v09a(b):
    n = _sensor(b)
    b.npn("Q2", 13)
    b.place("R2", "i8", "i14", "10k")
    b.place("R3", "t+13", "c13", "470")
    b.led("D1", "e13", "f13")
    b.netze(P="R1.1 R3.1", M="Q1.E Q2.E", Ober=n["Ober"], K=n["K"] + " R2.1",
            B="R2.2 Q2.B", Lampe="R3.2 D1.A", C="D1.K Q2.C")


@versuch("09b", "Dämmerungsschalter mit Schmitt-Trigger")
def v09b(b):
    n = _sensor(b)
    b.place_ic("U1", 12, "74HCT14")
    b.place("C1", "c12", "c10", "100 nF")
    b.place("R3", "i15", "i20", "470")
    b.led("D1", "j20", "b-20")
    b.netze(P="R1.1 U1.14 C1.1", M="Q1.E U1.7 U1.5 U1.9 U1.11 U1.13 C1.2 D1.K",
            Ober=n["Ober"], K=n["K"] + " U1.1", Eins="U1.2 U1.3",
            Aus="U1.4 R3.1", Lampe="R3.2 D1.A")


@versuch("10", "Dimmer mit PWM")
def v10(b):
    b.place_ic("U1", 12, "NE555")
    b.place("R1", "t+17", "c17", "1k")
    b.poti("P1", "c3")
    b.diode("D1", "b13", "b9")
    b.diode("D2", "d8", "d13")
    b.place("C1", "i13", "i11", "100 nF")
    b.place("R2", "i14", "i20", "10k")
    b.npn("Q1", 19)
    b.led("D5", "c21", "c19")
    b.led("D4", "b23", "b21")
    b.led("D3", "c25", "c23")
    b.place("R3", "b30", "b25", "220")
    b.netze(P="R1.1 U1.8 U1.4", M="U1.1 C1.2 Q1.E",
            Entladen="R1.2 U1.7 D1.A D2.K", Auf="D1.K P1.1", Ab="D2.A P1.3",
            Zeit="P1.W U1.2 U1.6 C1.1", Aus="U1.3 R2.1", B="R2.2 Q1.B",
            C="Q1.C D5.K", K1="D5.A D4.K", K2="D4.A D3.K", K3="D3.A R3.2", V9="R3.1")
    b.note("a30", "+9 V (rotes Kabel)", "#fb8c00")


@versuch("11", "Tongenerator")
def v11(b):
    b.place_ic("U1", 14, "NE555")
    b.place("R1", "t+15", "c15", "1k")
    b.place("R2", "d15", "d9", "1k")
    b.poti("P1", "c7")
    b.place("C1", "i15", "i13", "100 nF")
    b.place("R3", "i16", "i21", "220")
    b.place("LS1", "h21", "h23", "Piezo")
    b.netze(P="R1.1 U1.8 U1.4", M="U1.1 C1.2 LS1.2", Entladen="R1.2 U1.7 R2.1",
            Poti="R2.2 P1.3", Zeit="P1.W U1.2 U1.6 C1.1", Aus="U1.3 R3.1",
            Ton="R3.2 LS1.1")


@versuch("12", "Lichtschranke mit Zähler")
def v12(b):
    n = _sensor(b)
    b.place_ic("U1", 12, "74HCT14")
    b.place("C1", "c12", "c10", "100 nF")
    b.place_ic("U2", 24, "74HCT390")
    b.place("C2", "c24", "c22", "100 nF")
    for i, farbe in enumerate(("rot", "gelb", "grün", "rot")):
        x = 36 + 3 * i
        b.place(f"R{i + 2}", f"d{x}", f"g{x}", "470")
        b.led(f"D{i + 1}", f"j{x}", f"b-{x}", farbe)
        b.note(f"i{x}", str(2 ** i))
    b.netze(P="R1.1 U1.14 C1.1 U2.16 C2.1",
            M="Q1.E U1.7 U1.3 U1.5 U1.9 U1.11 U1.13 C1.2 C2.2 U2.8 U2.2 U2.12 "
              "U2.14 U2.15 D1.K D2.K D3.K D4.K",
            Ober=n["Ober"], K=n["K"] + " U1.1", Takt="U1.2 U2.1",
            Q1="U2.3 U2.4 R2.1", Q2="U2.5 R3.1", Q4="U2.6 R4.1", Q8="U2.7 R5.1",
            L1="R2.2 D1.A", L2="R3.2 D2.A", L4="R4.2 D3.A", L8="R5.2 D4.A")


@versuch("13", "Berührungsschalter mit Gedächtnis")
def v13(b):
    b.npn("Q1", 5)
    b.npn("Q2", 10)
    b.place("R1", "t+3", "c3", "100k")
    b.place("R2", "t+10", "c10", "100k")
    b.place("C1", "h10", "h12", "4,7 µF")
    b.place_ic("U1", 18, "74HCT14")
    b.place("C2", "c18", "c16", "100 nF")
    b.place_ic("U2", 30, "74HCT74")
    b.place("C3", "c30", "c28", "100 nF")
    b.place("R3", "i34", "i39", "470")
    b.led("D1", "j39", "b-39")
    b.netze(P="R1.1 R2.1 Q1.C U1.14 C2.1 U2.14 C3.1 U2.1 U2.4",
            M="Q2.E C1.2 U1.7 U1.3 U1.5 U1.9 U1.11 U1.13 C2.2 C3.2 U2.7 "
              "U2.10 U2.11 U2.12 U2.13 D1.K",
            Mitte="Q1.E Q2.B", Knoten="R2.2 Q2.C C1.1 U1.1", Takt="U1.2 U2.3",
            Rueck="U2.6 U2.2", Aus="U2.5 R3.1", Lampe="R3.2 D1.A",
            F1="R1.2", F2="Q1.B")
    b.note("e3", "Fühler 1", "#00897b").note("j6", "Fühler 2", "#00897b")


def baue(nr) -> Brett:
    titel, f = VERSUCHE[nr]
    b = Brett(f"Versuch {nr.lstrip('0')}: {titel}")
    f(b)
    b.crop(1)
    return b


def main(argv):
    OUT.mkdir(exist_ok=True)
    video = argv[argv.index("--video") + 1:] if "--video" in argv else []
    schlecht = 0
    for nr in VERSUCHE:
        b = baue(nr)
        fehler = pruefe(b)
        schlecht += bool(fehler)
        save_project(b.project, OUT / f"versuch{nr}.kiedit")
        load_project(OUT / f"versuch{nr}.kiedit")
        b.export_svg(OUT / f"versuch{nr}.svg", realistic=True)
        print(f"{nr:4s} {len(b.project.components):2d} Teile "
              f"{len(b.project.wires):2d} Drähte  {'; '.join(fehler) or 'ok'}")
        if nr.lstrip("0") in video or nr in video:
            b.export_story_video(OUT / f"versuch{nr}_hoch.mp4", portrait=True,
                                 pace=2.5, scale=1.0)
    return schlecht


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
