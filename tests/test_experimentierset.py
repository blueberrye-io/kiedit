"""Die Versuche des Experimentiersets als Pruefstein fuer den Steckbrett-Teil."""
import importlib.util
from pathlib import Path

import pytest

from kiedit.export.story import add_portrait_page
from kiedit.persistence.project_io import load_project, save_project
from kiedit.ui.notebook import Breadboard

_spec = importlib.util.spec_from_file_location(
    "versuche", Path(__file__).parent.parent / "demo/experimentierset/versuche.py")
versuche = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(versuche)


@pytest.mark.parametrize("nr", list(versuche.VERSUCHE))
def test_wiring_matches_intended_netlist(nr, tmp_path):
    b = versuche.baue(nr)
    assert versuche.pruefe(b) == []
    save_project(b.project, tmp_path / "v.kiedit")
    back = load_project(tmp_path / "v.kiedit")
    pins = lambda p: sorted(sorted(n.pins) for n in p.netlist().nets if n.pins)
    assert pins(back) == pins(b.project)


def test_checker_notices_a_wrong_wire():
    """Die Pruefung selbst: ein falscher und ein fehlender Draht fallen auf."""
    b = versuche.baue("01")
    b.wire("j7", "j8")                        # Kollektor mit Basis verbunden
    assert any("zusammen" in f for f in versuche.pruefe(b))
    b = versuche.baue("01")
    weg = next(w for w in b.project.wires if w.net == "GND" and w.path[0][1] == 8)
    b.project.remove_wire(weg)
    assert any("GND" in f for f in versuche.pruefe(b))


def test_crop_draws_only_the_used_columns():
    bb = Breadboard("full", rails=True)
    bb.place("R1", "c5", "c9", "1k")
    whole = bb._render_svg().count("<circle")
    bb.crop()
    svg = bb._render_svg()
    assert svg.count("<circle") < whole / 4
    assert ">4<" in svg and ">10<" in svg and ">63<" not in svg


def test_diode_is_not_drawn_as_led():
    bb = Breadboard("half")
    bb.place("D1", "a1", "a5", "1N4148", pins=("A", "K"))
    assert "#e53935" not in bb._render_svg(realistic=True)
    bb.place("D2", "c1", "c3", "LED", pins=("A", "K"))
    assert "#e53935" in bb._render_svg(realistic=True)


def test_portrait_page_is_upright():
    page = add_portrait_page(Breadboard("mini")._render_svg(), "Titel", "Text")
    assert 'width="1080" height="1920"' in page and "Titel" in page
