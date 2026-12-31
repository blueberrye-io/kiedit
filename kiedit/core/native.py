"""The C core (``ccore/``) for KiEdit's Python objects, via ctypes.

``autoroute``, ``check`` and ``optimize_placement`` use it when it has been
built (by ``pip install``, or ``make -C ccore`` in the source tree) and
otherwise compute in Python, with the same result.  ``KIEDIT_CORE=python`` in the environment switches it off;
:func:`enabled` tells which one is at work.
"""

from __future__ import annotations

import ctypes as C
import os
import warnings
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

from kiedit.core.model.board import ZoneType
from kiedit.core.model.component import Rotation
from kiedit.core.model.wire import Wire
from kiedit.core.route_trace import EventKind, RouteTrace
from kiedit.core.rules import Finding, Severity

LAYERS = ("B.Cu", "F.Cu")
_VERSION = 1


class Hole(C.Structure):
    _fields_ = [("row", C.c_int32), ("col", C.c_int32)]


class _Wire(C.Structure):
    _fields_ = [("net", C.c_int32), ("layer", C.c_int32), ("n", C.c_int32),
                ("path", C.POINTER(Hole))]


class _Event(C.Structure):
    _fields_ = [("kind", C.c_int32), ("iteration", C.c_int32),
                ("net", C.c_int32), ("wire", _Wire)]


class _Finding(C.Structure):
    _fields_ = [("severity", C.c_int32), ("rule", C.c_char_p), ("message", C.c_char_p),
                ("comp", C.c_int32), ("pin", C.c_int32), ("hole", Hole),
                ("n_nets", C.c_int32), ("nets", C.POINTER(C.c_char_p))]


class RouteOptions(C.Structure):
    _fields_ = ([(n, C.c_int32) for n in ("layer", "num_layers", "max_iterations")]
                + [(n, C.c_double) for n in (
                    "bend_penalty", "via_penalty", "pfac0", "pfac_mult", "history_inc",
                    "diagonal", "crossing", "covers", "over_part", "over_ic",
                    "under_part", "off_rail")]
                + [("max_passes", C.c_int32)])


_CALLBACK = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_double)


class PlaceOptions(C.Structure):
    _fields_ = [("seed", C.c_uint64), ("epochs", C.c_int32),
                ("moves_per_epoch", C.c_int32), ("fixed", C.POINTER(C.c_bool)),
                ("callback", _CALLBACK), ("context", C.c_void_p)]


def _library_path() -> Path | None:
    """The library of the source tree if built, else the installed one."""
    package = Path(__file__).resolve().parents[1]
    candidates = [package.parent / "ccore/build/libkiedit.dylib",
                  *(package / f"_ckiedit{suffix}" for suffix in EXTENSION_SUFFIXES)]
    return next((path for path in candidates if path.exists()), None)


def _load():
    path = _library_path()
    if path is None:
        return None
    try:
        lib = C.CDLL(str(path))
        version = lib.ki_version()
    except (OSError, AttributeError) as exc:
        warnings.warn(f"C core not usable, computing in Python: {exc}")
        return None
    if version != _VERSION:
        warnings.warn("C core is out of date, computing in Python: run make -C ccore")
        return None
    ptr, i, s, d, b = C.c_void_p, C.c_int, C.c_char_p, C.c_double, C.c_bool
    holes = C.POINTER(Hole)
    for name, result, *args in (
        ("version", i),
        ("board_create", ptr, i, i, d), ("board_breadboard", ptr, i, b), ("board_free", None, ptr),
        ("board_set_channel", i, ptr, i, d), ("board_add_gap", i, ptr, i, d),
        ("board_add_strip_group", i, ptr, C.POINTER(C.c_int32), i), ("board_add_bus_row", i, ptr, i),
        ("board_add_zone", i, ptr, b, i, i, i, i),
        ("board_same_strip", b, ptr, Hole, Hole),
        ("board_pad_mm", None, ptr, i, i, C.POINTER(d), C.POINTER(d)),
        ("project_create", ptr, ptr), ("project_free", None, ptr),
        ("project_add_component", i, ptr, holes, i, i, i, i),
        ("project_add_wire", i, ptr, s, i, holes, i),
        ("project_component_position", i, ptr, i, holes, C.POINTER(i)),
        ("project_body", i, ptr, i, holes, i),
        ("project_fit", i, ptr, holes, i, i, i, i, i, holes, C.POINTER(i)),
        ("project_describe", i, ptr, i, s, b), ("project_describe_pin", i, ptr, i, i, s, b),
        ("check", ptr, ptr, b, b), ("report_free", None, ptr), ("report_count", i, ptr),
        ("report_finding", _Finding, ptr, i),
        ("nets_create", ptr), ("nets_free", None, ptr), ("nets_add", i, ptr, s),
        ("nets_add_pad", i, ptr, i, i, i), ("nets_add_pin", i, ptr, i, i, i),
        ("route_options_init", None, C.POINTER(RouteOptions)),
        ("route", ptr, ptr, ptr, C.POINTER(RouteOptions)), ("routing_free", None, ptr),
        ("routing_status", i, ptr), ("routing_message", s, ptr),
        ("routing_wire_count", i, ptr), ("routing_wire", _Wire, ptr, i),
        ("routing_event_count", i, ptr), ("routing_event", _Event, ptr, i),
        ("netlist_build", ptr, ptr), ("netlist_free", None, ptr), ("netlist_count", i, ptr),
        ("netlist_at", i, ptr, i, i, i), ("netlist_of_pin", i, ptr, i, i),
        ("netlist_name_count", i, ptr, i), ("netlist_name", s, ptr, i, i),
        ("place_options_init", None, C.POINTER(PlaceOptions)),
        ("hpwl", d, ptr, ptr), ("place", d, ptr, ptr, C.POINTER(PlaceOptions)),
    ):
        f = getattr(lib, "ki_" + name)
        f.restype, f.argtypes = result, args
    return lib


lib = _load()


def enabled() -> bool:
    """True if the C core is built and not switched off."""
    return lib is not None and os.environ.get("KIEDIT_CORE") != "python"


class Unsupported(Exception):
    """The C core cannot represent this project; compute in Python."""


def _check(code: int) -> int:
    """Pass an index or KI_OK on; refuse what the C core refuses."""
    if code < 0:
        raise Unsupported({-1: "invalid argument", -2: "hole outside the board"}.get(code, str(code)))
    return code


def _layer(name: str) -> int:
    if name not in LAYERS:
        raise Unsupported(f"layer {name!r}")
    return LAYERS.index(name)


def _holes(points):
    return (Hole * len(points))(*[tuple(p) for p in points])


class _Handle:
    def __init__(self, ptr, free):
        if not ptr:
            raise Unsupported("invalid argument")
        self.ptr, self._free = ptr, free

    def __del__(self):
        if getattr(self, "ptr", None):
            self._free(self.ptr)


class CBoard(_Handle):
    def __init__(self, board):
        super().__init__(lib.ki_board_create(board.rows, board.cols, board.pitch_mm), lib.ki_board_free)
        if board.gap_after_row is not None:
            _check(lib.ki_board_set_channel(self.ptr, board.gap_after_row, board.gap_mm))
        for after, mm in board.extra_gaps.items():
            _check(lib.ki_board_add_gap(self.ptr, after, mm))
        for group in board.strip_groups:
            _check(lib.ki_board_add_strip_group(self.ptr, (C.c_int32 * len(group))(*group), len(group)))
        for row in board.bus_rows:
            _check(lib.ki_board_add_bus_row(self.ptr, row))
        for z in board.zones:
            _check(lib.ki_board_add_zone(self.ptr, z.zone_type != ZoneType.FREE,
                                         z.row_start, z.col_start, z.rows, z.cols))


class CProject(_Handle):
    def __init__(self, project):
        self.board = CBoard(project.board)        # keeps the board alive
        super().__init__(lib.ki_project_create(self.board.ptr), lib.ki_project_free)
        self.components = list(project.components)
        self.index = {id(comp): i for i, comp in enumerate(self.components)}
        for index, comp in enumerate(self.components):
            pins = _holes([(p.row_offset, p.col_offset) for p in comp.comp_def.pins])
            _check(lib.ki_project_add_component(
                self.ptr, pins, len(pins), comp.row, comp.col, comp.rotation.value // 90))
            lib.ki_project_describe(self.ptr, index, comp.ref.encode(),
                                    comp.comp_def.category in ("ic", "mcu"))
            for i, pin in enumerate(comp.comp_def.pins):
                lib.ki_project_describe_pin(self.ptr, index, i, pin.name.encode(),
                                            pin.name in comp.no_connect)
        for wire in project.wires:
            _check(lib.ki_project_add_wire(self.ptr, wire.net.encode(), _layer(wire.layer),
                                           _holes(wire.path), len(wire.path)))

    def position(self, comp):
        origin, turns = Hole(), C.c_int()
        _check(lib.ki_project_component_position(self.ptr, self.index[id(comp)], origin, turns))
        return origin.row, origin.col, Rotation(90 * turns.value)


class CNets(_Handle):
    def __init__(self):
        super().__init__(lib.ki_nets_create(), lib.ki_nets_free)

    def add(self, name, pads=(), pins=()):
        net = _check(lib.ki_nets_add(self.ptr, name.encode()))
        for row, col in pads:
            _check(lib.ki_nets_add_pad(self.ptr, net, row, col))
        for comp, pin in pins:
            _check(lib.ki_nets_add_pin(self.ptr, net, comp, pin))


def route(project, connections, **options):
    """Route like ``Router.route``; returns ``(wires, trace)``, adds nothing.

    Raises ValueError if a net cannot be routed.  The failed run's trace is
    on the exception as ``trace``.
    """
    names, nets, proj = list(connections), CNets(), CProject(project)
    for name in names:
        nets.add(name, connections[name])
    opt = RouteOptions()
    lib.ki_route_options_init(opt)
    for key, value in options.items():
        if key not in dict(RouteOptions._fields_):
            raise TypeError(f"unknown option {key!r}")
        setattr(opt, key, _layer(value) if key == "layer" else value)
    out = _Handle(lib.ki_route(proj.ptr, nets.ptr, opt), lib.ki_routing_free)

    def path(w):
        return [(w.path[k].row, w.path[k].col) for k in range(w.n)]

    trace, kinds = RouteTrace(), list(EventKind)
    wires = [Wire(net=names[w.net], path=path(w), layer=LAYERS[w.layer])
             for w in (lib.ki_routing_wire(out.ptr, i) for i in range(lib.ki_routing_wire_count(out.ptr)))]
    message = lib.ki_routing_message(out.ptr).decode()
    for i in range(lib.ki_routing_event_count(out.ptr)):
        e = lib.ki_routing_event(out.ptr, i)
        kind = kinds[e.kind]
        net = names[e.net] if e.net >= 0 else None
        info = f"{len(wires)} wires" if kind is EventKind.ROUTE_COMPLETE else ""
        if kind is EventKind.NET_FAILED and project.board.has_strips:
            net, info = None, message           # as the prototype reports it
        trace.emit(kind, iteration=e.iteration, net=net,
                   path=path(e.wire) if e.wire.n else None,
                   layer=LAYERS[e.wire.layer] if e.wire.n else None, info=info)
    if lib.ki_routing_status(out.ptr):
        error = ValueError(message)
        error.trace = trace
        raise error
    return wires, trace


def netlist(project):
    """``(at, pins, names)``: net index per (row, col, layer) and per
    (ref, pin name), and the declared names of each net."""
    proj = CProject(project)
    n = _Handle(lib.ki_netlist_build(proj.ptr), lib.ki_netlist_free)
    at = {(r, c, LAYERS[k]): net
          for r in range(project.board.rows) for c in range(project.board.cols) for k in (0, 1)
          if (net := lib.ki_netlist_at(n.ptr, r, c, k)) >= 0}
    pins = {(comp.ref, pin.name): lib.ki_netlist_of_pin(n.ptr, proj.index[id(comp)], i)
            for comp in project.components for i, pin in enumerate(comp.comp_def.pins)}
    names = [[lib.ki_netlist_name(n.ptr, net, i).decode() for i in range(lib.ki_netlist_name_count(n.ptr, net))]
             for net in range(lib.ki_netlist_count(n.ptr))]
    return at, pins, names


def check(project, *, power=True, decoupling=False) -> list[Finding]:
    """Like ``kiedit.core.rules.check``."""
    for comp in project.components:
        names = {pin.name for pin in comp.comp_def.pins}
        if len(names) < len(comp.comp_def.pins):        # L293D: four pins "GND"
            raise Unsupported(f"{comp.ref} has pins of the same name")
    proj = CProject(project)
    r = _Handle(lib.ki_check(proj.ptr, power, decoupling), lib.ki_report_free)
    out = []
    for f in (lib.ki_report_finding(r.ptr, i) for i in range(lib.ki_report_count(r.ptr))):
        comp = project.components[f.comp] if f.comp >= 0 else None
        out.append(Finding(
            (Severity.ERROR, Severity.WARNING)[f.severity], f.rule.decode(), f.message.decode(),
            component=comp.ref if comp else None,
            pin=comp.comp_def.pins[f.pin].name if f.pin >= 0 else None,
            pad=(f.hole.row, f.hole.col) if f.hole.row >= 0 else None,
            nets=[f.nets[k].decode() for k in range(f.n_nets)]))
    return out


def fit(project, comp):
    """``(result, hole, ref of the part in the way)``; result 0 means it fits."""
    proj, where, other = CProject(project), Hole(), C.c_int()
    pins = _holes([(p.row_offset, p.col_offset) for p in comp.comp_def.pins])
    result = _check(lib.ki_project_fit(proj.ptr, pins, len(pins), comp.row, comp.col,
                                       comp.rotation.value // 90, -1, where, other))
    return result, (where.row, where.col), project.components[other.value].ref if other.value >= 0 else None


def optimize_placement(project, nets, *, fixed=(), seed=0, epochs=80,
                       moves_per_epoch=None, on_epoch=None) -> float:
    """Like ``kiedit.core.placer.optimize_placement``.

    *on_epoch* is called with ``(epoch, cost, {ref: (row, col, rotation)})``.
    """
    proj, cnets = CProject(project), CNets()
    for net in nets:
        cnets.add(net.name, net.anchors,
                  [(proj.index[id(c)], next(i for i, p in enumerate(c.comp_def.pins) if p is pin))
                   for c, pin in net.pins])

    def positions():
        return {c.ref: proj.position(c) for c in project.components}

    opt = PlaceOptions()
    lib.ki_place_options_init(opt)
    if not 0 <= seed < 2 ** 64:
        raise Unsupported("seed")
    opt.seed, opt.epochs, opt.moves_per_epoch = seed, epochs, moves_per_epoch or 0
    opt.fixed = (C.c_bool * max(1, len(project.components)))(*[c.ref in fixed for c in project.components])
    if on_epoch:
        opt.callback = _CALLBACK(lambda _ctx, epoch, cost: on_epoch(epoch, cost, positions()))
    cost = lib.ki_place(proj.ptr, cnets.ptr, opt)
    if cost < 0:
        raise ValueError("invalid nets or options")
    for comp in project.components:
        comp.row, comp.col, comp.rotation = proj.position(comp)
    return cost
