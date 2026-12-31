"""KiEdit works the same with and without the C core."""

import pytest

from kiedit.core import native
from kiedit.core.model.wire import Wire
from kiedit.ui.notebook import Breadboard, Perfboard


def _circuit(kind):
    if kind == "breadboard":
        bb = Breadboard("half", rails=True)
        bb.place_ic("U1", 10, "LM324")
        bb.place("R1", "a3", "a7", "10k")
        bb.connect("U1.OUT1", "R1.1", net="out")
        return bb.autoroute()
    pb = Perfboard(20, 24)
    pb.place_lib("U1", (3, 6), "CD4017")
    pb.place("R1", (15, 2), (15, 6), "1k")
    pb.place("D1", (17, 9), (18, 9), "red")
    pb.net("GND", "U1.VSS", "U1.CLK_INH", "D1.2")
    pb.net("q0", "U1.Q0", "R1.1")
    pb.net("led", "R1.2", "D1.1")
    return pb.autoplace(seed=2, epochs=10)


@pytest.mark.skipif(native.lib is None, reason="C core not built")
@pytest.mark.parametrize("kind", ["breadboard", "perfboard"])
def test_same_result(kind, monkeypatch):
    monkeypatch.delenv("KIEDIT_CORE", raising=False)
    calls = []
    route = native.route
    monkeypatch.setattr(native, "route", lambda *a, **k: calls.append(1) or route(*a, **k))
    c = _circuit(kind)
    assert calls
    findings = c.check()
    monkeypatch.setenv("KIEDIT_CORE", "python")
    calls.clear()
    python = _circuit(kind)
    assert not calls
    assert c.project == python.project
    assert c._trace.events == python._trace.events
    assert repr(findings) == repr(python.check())


def test_falls_back_to_python():
    pb = Perfboard(12, 12)
    pb.project.wires.append(Wire("x", [(9, 0), (9, 1)], "In1.Cu"))     # a layer C does not know
    pb.connect((0, 0), (0, 4), net="a")
    pb.autoroute()
    assert [w.net for w in pb.project.wires] == ["x", "a"]
    pb = Perfboard(20, 20)
    pb.place_lib("U1", (2, 5), "L293D")                                # four pins "GND"
    pb.check()


def test_errors_are_the_same(monkeypatch):
    messages = []
    for mode in ("", "python"):
        monkeypatch.setenv("KIEDIT_CORE", mode)
        bb = Breadboard("mini")
        for i, row in enumerate("abcde"):
            bb.place(f"R{i}", f"{row}1", f"{row}5", "1k")
        bb.connect("a1", "a9", net="full")
        with pytest.raises(ValueError) as err:
            bb.autoroute()
        messages.append(str(err.value))
    assert messages[0] == messages[1] != ""
