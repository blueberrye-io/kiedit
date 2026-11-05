"""Steckbrett mit Versorgungsschienen, ICs ueber dem Mittelgraben, Notizen."""
import pytest

from kiedit.core.library.boards import make_breadboard
from kiedit.persistence.project_io import save_project, load_project
from kiedit.ui.notebook import Breadboard, parse_addr


def test_classic_breadboard_unchanged():
    """Ohne rails bleibt alles beim Alten: Reihe 0 = a, Streifen a–e / f–j."""
    b = make_breadboard("half")
    assert b.rows == 10 and b.row_labels is None and not b.bus_rows
    assert parse_addr("a3", b) == (0, 2)
    assert b.connected_strip(0, 2) == frozenset((r, 2) for r in range(5))


def test_rails_rows_and_addresses():
    b = make_breadboard("half", rails=True)
    assert b.rows == 14
    assert parse_addr("t+1", b) == (0, 0)
    assert parse_addr("t-5", b) == (1, 4)
    assert parse_addr("a3", b) == (2, 2)
    assert parse_addr("j3", b) == (11, 2)
    assert parse_addr("b-30", b) == (12, 29)
    assert parse_addr("b+30", b) == (13, 29)
    with pytest.raises(ValueError):
        parse_addr("k3", b)


def test_rail_connects_whole_row_strips_per_column():
    b = make_breadboard("half", rails=True)
    assert b.connected_strip(0, 4) == frozenset((0, c) for c in range(30))
    assert b.connected_strip(2, 4) == frozenset((r, 4) for r in range(2, 7))   # a–e
    assert b.connected_strip(9, 4) == frozenset((r, 4) for r in range(7, 12))  # f–j
    # die Schienen liegen eine Teilung weiter weg, der Graben 5,08 mm
    assert b.pad_mm(2, 0)[1] - b.pad_mm(1, 0)[1] == pytest.approx(5.08)
    assert b.pad_mm(7, 0)[1] - b.pad_mm(6, 0)[1] == pytest.approx(7.62)


def test_place_ic_straddles_channel():
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "LM324")
    pos = {name: (r, c) for name, r, c in bb.project.components[0].pin_positions()}
    f, e = parse_addr("f1", bb.project.board)[0], parse_addr("e1", bb.project.board)[0]
    assert pos["OUT1"] == (f, 9)          # Pin 1 links unten
    assert pos["VCC"] == (f, 12)          # Pin 4
    assert pos["OUT2"] == (f, 15)         # Pin 7
    assert pos["OUT3"] == (e, 15)         # Pin 8 gegenueber Pin 7
    assert pos["OUT4"] == (e, 9)          # Pin 14 gegenueber Pin 1
    with pytest.raises(ValueError):
        bb.place_ic("U2", 25, "LM324")    # passt nicht mehr aufs Brett


def test_rail_wire_reaches_ic_supply_pin():
    """Draht von der Schiene in die Spalte des VCC-Pins: Netz verbindet beides."""
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "LM324")
    bb.place("R1", "t+3", "a3", "0")      # irgendein Teil an der Schiene
    bb.wire("t+20", "j13", color="red")   # Schiene → Spalte von Pin 4 (f13)
    nl = bb.project.netlist()
    assert nl.net_of_pin("U1", "VCC") is nl.net_of_pin("R1", "1")


def test_svg_shows_rails_notch_and_notes():
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "LM324")
    bb.note("b+30", "+9 V", color="red")
    svg = bb._render_svg()
    assert svg.count('stroke="#e53935" stroke-width="1.6"') == 2   # zwei Plus-Schienen
    assert "A5,5 0 0 1" in svg                                     # Kerbe
    assert "+9 V" in svg and 'text-anchor="end"' in svg            # Notiz am rechten Rand


def test_save_load_keeps_breadboard_and_geometry(tmp_path):
    """Frueher gingen beim Speichern Graben/Streifen und place()-Geometrie verloren."""
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 10, "LM324")
    bb.place("R1", "a3", "a8", "10k")
    path = tmp_path / "x.kiedit"
    save_project(bb.project, path)
    p = load_project(path)
    assert p.board.row_labels == bb.project.board.row_labels
    assert p.board.bus_rows == bb.project.board.bus_rows
    assert p.board.connected_strip(2, 4) == bb.project.board.connected_strip(2, 4)
    orig = {c.ref: sorted(c.pin_positions()) for c in bb.project.components}
    back = {c.ref: sorted(c.pin_positions()) for c in p.components}
    assert back == orig
    assert next(c for c in p.components if c.ref == "U1").comp_def.body == "dip"


def test_autoroute_ties_strips_to_rails_with_straight_jumpers():
    bb = Breadboard("half", rails=True)
    bb.place("R1", "c5", "c9", "1k")
    bb.connect("R1.1", "t+3", net="VCC", color="red")
    bb.connect("R1.2", "b-3", net="GND", color="blue")
    bb.autoroute()
    paths = {w.net: w.path for w in bb.project.wires}
    b = bb.project.board
    assert paths["VCC"] == [parse_addr("a5", b), parse_addr("t+5", b)]   # gerade nach oben
    assert len(paths["GND"]) == 2 and paths["GND"][1][0] == parse_addr("b-1", b)[0]
    nl = bb.project.netlist()
    assert nl.net_of_pin("R1", "1") is not nl.net_of_pin("R1", "2")


def test_signal_trace_never_runs_through_a_rail():
    """Ein Signalpfad durch eine Schiene wuerde das Netz mit ihr kurzschliessen."""
    bb = Breadboard("half", rails=True)
    bb.connect("j3", "j9", net="sig")
    bb.autoroute()
    b = bb.project.board
    for w in bb.project.wires:
        assert all(r not in b.bus_rows for r, _ in w.path)


def test_place_ic_flipped_puts_pin1_top_right():
    bb = Breadboard("half", rails=True)
    bb.place_ic("U1", 12, "LM324", flip=True)
    b = bb.project.board
    pos = {name: (r, c) for name, r, c in bb.project.components[0].pin_positions()}
    assert pos["OUT1"] == parse_addr("e18", b)
    assert pos["VCC"] == parse_addr("e15", b)     # Pin 4 oben -> obere Schiene
    assert pos["GND"] == parse_addr("f15", b)     # Pin 11 unten
    assert pos["OUT4"] == parse_addr("f18", b)
    assert "A5,5 0 0 0" in bb._render_svg()        # Kerbe rechts


def test_rail_color_override():
    bb = Breadboard("half", rails=True)
    bb.rail_color("t-", "black")
    svg = bb._render_svg()
    assert 'stroke="#333" stroke-width="1.6"' in svg
    with pytest.raises(ValueError):
        bb.rail_color("a", "black")
