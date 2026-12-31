"""Drahtbruecken-Router fuers Steckbrett (kiedit.core.bridges)."""
import random

import pytest

from kiedit.core.bridges import _cross, _on, _over_box
from kiedit.ui.notebook import Breadboard, parse_addr


def nets_match(bb, nets):
    """Die Geometrie ergibt genau die gewollten Netze: verbunden und getrennt."""
    nl = bb.project.netlist()
    seen = {}
    for name, pins in nets.items():
        at = [nl.net_at(*bb._resolve(p)) for p in pins]
        assert None not in at, f"{name}: Bein ohne Netz"
        found = {id(net) for net in at}
        assert len(found) == 1, f"{name} ist nicht durchgehend"
        root = found.pop()
        assert root not in seen, f"{name} und {seen[root]} sind kurzgeschlossen"
        seen[root] = name
    assert not nl.shorts()


def ends(bb):
    return [tuple(p) for w in bb.project.wires for p in (w.path[0], w.path[-1])]


def test_geometry_helpers():
    assert _cross((0, 0), (2, 2), (0, 2), (2, 0))
    assert not _cross((0, 0), (2, 0), (2, 0), (2, 2))        # nur beruehrt
    assert _on((1, 0), (0, 0), (2, 0)) and not _on((0, 0), (0, 0), (2, 0))
    assert _over_box((0, 1), (4, 1), (1, 0, 3, 2))
    assert not _over_box((0, 0), (4, 0), (1, 0, 3, 2))       # nur am Rand entlang


def test_ic_pin_between_occupied_strips_is_reachable():
    """Der alte Router meldete hier „no path between pad groups“."""
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "NE555")
    nets = {"A": ("U1.2", "U1.6"), "B": ("U1.3", "R1.1"), "C": ("U1.7", "R2.1")}
    bb.place("R1", "a20", "a24", "1k")
    bb.place("R2", "j20", "j24", "1k")
    for n, pins in nets.items():
        bb.connect(*pins, net=n)
    bb.autoroute()
    nets_match(bb, nets)


def test_every_wire_end_has_its_own_hole():
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 8, "LM324")
    for i, p in enumerate((1, 3, 5, 7, 9, 11)):
        bb.connect(f"U1.{p}", f"a{18 + 2 * i}", net=f"n{p}")
    bb.connect("U1.4", "t+1", net="VCC")
    bb.autoroute()
    legs = [(r, c) for comp in bb.project.components
            for _, r, c in comp.pin_positions()]
    used = ends(bb) + legs
    assert len(used) == len(set(used))


def test_scarce_holes_do_not_strand_a_strip():
    """Ein Streifen mit nur einem freien Loch muss Endpunkt bleiben."""
    bb = Breadboard("half")
    for r, row in enumerate("abcd"):           # Spalte 5 oben: nur e5 frei
        bb.place(f"R{r}", f"{row}5", f"{row}{10 + 4 * r}", "1k")
    bb.connect("a5", "a6", "a3", "a2", net="n")
    bb.autoroute()
    c5 = [p for p in ends(bb) if p in bb.project.board.connected_strip(0, 4)]
    assert len(bb.project.wires) == 3 and len(c5) == 1


def test_full_strip_gives_a_clear_error():
    bb = Breadboard("half")
    for r, row in enumerate("abcde"):
        bb.place(f"R{r}", f"{row}5", f"{row}{10 + 3 * r}", "1k")
    bb.connect("a5", "a1", net="voll")
    with pytest.raises(ValueError, match="voll.*no free hole"):
        bb.autoroute()


def test_existing_wire_is_not_laid_twice():
    bb = Breadboard("half")
    bb.wire("b3", "b9", net="sig")
    bb.connect("a3", "a9", net="sig")
    bb.autoroute()
    assert len(bb.project.wires) == 1


def test_supply_pins_go_straight_to_the_rail():
    bb = Breadboard("half", rails=True)
    bb.place("R1", "c5", "c12", "1k")
    bb.place("R2", "d8", "d15", "1k")
    bb.connect("R1.1", "R2.1", "t+1", net="VCC")
    bb.autoroute()
    top = parse_addr("t+1", bb.project.board)[0]
    assert len(bb.project.wires) == 2
    for w in bb.project.wires:
        assert w.path[1][0] == top and w.path[0][1] == w.path[1][1]


@pytest.mark.parametrize("seed", range(25))
def test_random_circuits_match_their_netlist(seed):
    """Zufaellige Schaltungen: die Verdrahtung ergibt genau die Netzliste,
    unabhaengig von der Reihenfolge, in der die Netze genannt werden."""
    def build(shuffle):
        rng = random.Random(seed)
        bb = Breadboard("full", rails=True)
        bb.place_ic("U1", 5, "LM324")
        bb.place_ic("U2", 25, "NE555")
        pins = [f"U1.{i}" for i in range(1, 15)] + [f"U2.{i}" for i in range(1, 9)]
        for i in range(6):
            row = "bi"[i % 2]
            bb.place(f"R{i}", f"{row}{36 + 4 * (i // 2)}", f"{row}{39 + 4 * (i // 2)}", "1k")
            pins += [f"R{i}.1", f"R{i}.2"]
        rng.shuffle(pins)
        nets = {}
        while len(pins) > 4:
            k = rng.randint(2, 4)
            nets[f"n{len(nets)}"], pins = pins[:k], pins[k:]
        items = list(nets.items())
        if shuffle:
            items.reverse()
        for n, p in items:
            bb.connect(*p, net=n)
        bb.autoroute()
        return bb, nets

    a, nets = build(False)
    b, _ = build(True)
    nets_match(a, nets)
    assert len(ends(a)) == len(set(ends(a)))
    key = lambda bb: sorted((w.net, tuple(w.path)) for w in bb.project.wires)
    assert key(a) == key(b)
