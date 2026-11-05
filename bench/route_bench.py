"""Parameter-tuning harness for the negotiated-congestion autorouter.

The router has several knobs (`Router.__init__`) that trade routing quality
(wire length, jumper count, straightness) against effort (passes, runtime):

    bend_penalty   via_penalty   pfac0   pfac_mult   history_inc   max_iterations

There is no single right value — the sweet spot depends on the circuit, and
we will want to re-tune as the router and the demo set evolve.  This module
is the reusable rig for that: a set of benchmark scenarios, a metrics
collector, and a grid sweep that ranks parameter sets across all scenarios.

Run it::

    PYTHONPATH=. python bench/route_bench.py            # baseline table
    PYTHONPATH=. python bench/route_bench.py --sweep     # full grid (~3 min)
    PYTHONPATH=. python bench/route_bench.py --sweep --knobs pfac0 history_inc
    PYTHONPATH=. python bench/route_bench.py --scenarios shiftchain

Add a scenario by registering a ``() -> (Project, connections)`` builder in
``SCENARIOS``; add a knob by listing it in ``DEFAULT_GRID``.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import asdict, dataclass, replace
from itertools import product

from kiedit.core.library.boards.generic import make_generic
from kiedit.core.model.project import Project
from kiedit.core.router import (
    _HISTORY_INC,
    _MAX_ITERATIONS,
    _PFAC0,
    _PFAC_MULT,
    _VIA_PENALTY,
    Router,
)


# ── Tunable parameters ──────────────────────────────────────────────


@dataclass(frozen=True)
class RouterParams:
    """One point in the router's parameter space.

    Defaults mirror ``Router``'s own defaults, so ``RouterParams()`` is the
    current shipped behaviour and every sweep is measured against it.
    """

    bend_penalty: float = 2.0
    via_penalty: float = _VIA_PENALTY
    pfac0: float = _PFAC0
    pfac_mult: float = _PFAC_MULT
    history_inc: float = _HISTORY_INC
    max_iterations: int = _MAX_ITERATIONS


DEFAULT = RouterParams()


# ── Metrics ─────────────────────────────────────────────────────────


@dataclass
class RouteResult:
    """Outcome + quality metrics of routing one scenario with one param set."""

    scenario: str
    ok: bool
    error: str = ""
    segments: int = 0       # number of wire segments laid
    length: int = 0         # total copper length in grid steps
    jumpers: int = 0        # segments forced onto the F.Cu jumper layer
    bends: int = 0          # direction changes across all segments
    iterations: int = 0     # rip-up/reroute passes the run took
    time_ms: float = 0.0

    def score(self) -> float:
        """Lower is better.  Failures rank worst (``inf``).

        Quality cost weights what we care about: short copper, few jumpers
        (each needs two solder vias and crosses to the component side), few
        corners, and quick convergence.
        """
        if not self.ok:
            return float("inf")
        return self.length + 8 * self.jumpers + 0.5 * self.bends + 2 * self.iterations


def _bends(path: list[tuple[int, int]]) -> int:
    """Count direction changes along a single segment path."""
    turns = 0
    for i in range(2, len(path)):
        d_prev = (path[i - 1][0] - path[i - 2][0], path[i - 1][1] - path[i - 2][1])
        d_cur = (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
        if d_prev != d_cur:
            turns += 1
    return turns


def run(scenario: str, params: RouterParams = DEFAULT) -> RouteResult:
    """Route one scenario with one parameter set and collect metrics."""
    project, connections = SCENARIOS[scenario]()
    router = Router(project.board, **asdict(params))
    router.seed_obstacles(project)

    t0 = time.perf_counter()
    try:
        wires = router.route(connections)
    except ValueError as exc:
        return RouteResult(
            scenario, ok=False, error=str(exc),
            iterations=router.trace.iterations,
            time_ms=(time.perf_counter() - t0) * 1000,
        )
    dt = (time.perf_counter() - t0) * 1000

    base_layer = router._layer_names[0]
    return RouteResult(
        scenario, ok=True,
        segments=len(wires),
        length=sum(len(w.path) - 1 for w in wires),
        jumpers=sum(1 for w in wires if w.layer != base_layer),
        bends=sum(_bends(w.path) for w in wires),
        iterations=router.trace.iterations,
        time_ms=dt,
    )


# ── Benchmark scenarios ─────────────────────────────────────────────
#
# Each builder returns (Project, {net: [pads...]}) with components placed
# but nothing routed yet.  Keep them deterministic and pure.


def _scn_crossing() -> tuple[Project, dict]:
    """3×3: two diameters must cross — needs exactly one jumper."""
    proj = Project(name="crossing", board=make_generic(3, 3))
    return proj, {"A": [(1, 0), (1, 2)], "B": [(0, 1), (2, 1)]}


def _scn_corridor() -> tuple[Project, dict]:
    """A straight run that another net must cross mid-corridor."""
    proj = Project(name="corridor", board=make_generic(3, 8))
    return proj, {"A": [(1, 0), (1, 5)], "B": [(0, 2), (2, 2)]}


def _scn_swap() -> tuple[Project, dict]:
    """N nets whose endpoints are reversed left↔right — every pair crosses."""
    proj = Project(name="swap", board=make_generic(9, 12))
    n = 5
    return proj, {f"n{i}": [(i, 0), (n - 1 - i, 11)] for i in range(n)}


def _scn_comb() -> tuple[Project, dict]:
    """Interleaved comb: top pads fan to bottom pads in shuffled order."""
    proj = Project(name="comb", board=make_generic(10, 10))
    order = [3, 0, 4, 1, 2]
    return proj, {f"c{i}": [(0, 2 * i), (9, 2 * order[i])] for i in range(5)}


def _scn_tnet() -> tuple[Project, dict]:
    """A 3-terminal T — the minimal case where Steiner beats a pad-only MST."""
    proj = Project(name="tnet", board=make_generic(5, 5))
    return proj, {"N": [(0, 0), (0, 4), (4, 2)]}


def _scn_star() -> tuple[Project, dict]:
    """A 5-terminal star (centre + 4 corners) — multi-branch Steiner tree."""
    proj = Project(name="star", board=make_generic(9, 9))
    return proj, {"N": [(4, 4), (0, 0), (0, 8), (8, 0), (8, 8)]}


def _scn_power() -> tuple[Project, dict]:
    """Power distribution (multi-point VCC) with two signals crossing it.

    Combines all three pressures: a Steiner-friendly multi-tap net, plus
    crossings that force jumpers, plus contention that needs several passes.
    """
    proj = Project(name="power", board=make_generic(12, 12))
    return proj, {
        "VCC": [(0, 0), (0, 11), (11, 0), (11, 11), (5, 5)],
        "sig1": [(0, 5), (11, 5)],
        "sig2": [(5, 0), (5, 11)],
    }


def _scn_cd4017() -> tuple[Project, dict]:
    """The real CD4017 LED-chaser from demo/JL/11 — the acceptance circuit."""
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

    pb.connect("U1.VDD", "SW1.1", (20, 0), net="VCC")
    pb.connect("U1.VSS", "U1.CLK_INH", (2, 20), (18, 9), (18, 17), (18, 25),
               (20, 2), net="GND")
    pb.connect("SW1.2", (2, 16), "U1.CLK", net="CLK")
    pb.connect("U1.Q3", "U1.RESET", net="autoreset")
    pb.connect("U1.Q0", (16, 6), net="q0")
    pb.connect((16, 8), (18, 8), net="led0")
    pb.connect("U1.Q1", (16, 14), net="q1")
    pb.connect((16, 16), (18, 16), net="led1")
    pb.connect("U1.Q2", (16, 22), net="q2")
    pb.connect((16, 24), (18, 24), net="led2")

    connections = {net: list(pads) for net, pads in pb._pending.items()}
    return pb.project, connections


def _scn_shiftchain() -> tuple[Project, dict]:
    """Three ICs: an ATmega328P driving two cascaded 74HC595s.

    The biggest scenario — a DIP-28 plus two DIP-16s on a 24×30 board, with
    power rails tapping all three packages and a 3-terminal clock bus running
    between them.  Where ``cd4017`` has one IC and short hops, this forces
    long multi-terminal Steiner trees through the corridors *between* chip
    bodies, which is what stresses the congestion history.
    """
    from kiedit.ui.notebook import Perfboard

    pb = Perfboard(24, 30)
    pb.place_lib("U1", (2, 2), "ATMega328P-PU")     # DIP-28: rows 2..15
    pb.place_lib("U2", (2, 14), "74HC595")          # DIP-16: rows 2..9
    pb.place_lib("U3", (12, 14), "74HC595")         # DIP-16: rows 12..19
    pb.place("J1", (22, 0), (22, 2), "VCC/GND")

    # SRCLR tied high, OE tied low — the usual always-on shift-register wiring.
    pb.connect("U1.VCC", "U1.AVCC", "U2.VCC", "U3.VCC",
               "U2.SRCLR", "U3.SRCLR", (22, 0), net="VCC")
    pb.connect("U1.GND", "U1.GND2", "U2.GND", "U3.GND",
               "U2.OE", "U3.OE", (22, 2), net="GND")
    pb.connect("U1.PB3/MOSI", "U2.SER", net="SER")
    pb.connect("U1.PB5/SCK", "U2.SRCLK", "U3.SRCLK", net="SRCLK")
    pb.connect("U1.PB2/SS", "U2.RCLK", "U3.RCLK", net="RCLK")
    pb.connect("U2.QH'", "U3.SER", net="CHAIN")

    connections = {net: list(pads) for net, pads in pb._pending.items()}
    return pb.project, connections


SCENARIOS: dict[str, callable] = {
    "crossing": _scn_crossing,
    "corridor": _scn_corridor,
    "swap": _scn_swap,
    "comb": _scn_comb,
    "tnet": _scn_tnet,
    "star": _scn_star,
    "power": _scn_power,
    "cd4017": _scn_cd4017,
    "shiftchain": _scn_shiftchain,
}


# ── Grid sweep ──────────────────────────────────────────────────────

# Values to try per knob.  Cartesian product → one RouterParams per combo.
#
# All six router knobs are listed; the full product is 729 combos (~3 min).
# Use ``--knobs bend_penalty via_penalty`` to sweep a focused subset — the
# knobs left out keep their shipped default.
#
# Note on ``max_iterations``: it is a *cap*, not a cost.  Every scenario here
# converges well inside 20 passes, so its three values only tell combos apart
# that would otherwise fail to converge at all.  Sweeping it is cheap insurance
# against a parameter set that only looks good because it gave up early.
DEFAULT_GRID: dict[str, list] = {
    "bend_penalty": [1.0, 2.0, 4.0],
    "via_penalty": [4.0, 6.0, 10.0],
    "pfac0": [0.25, 0.5, 1.0],
    "pfac_mult": [1.4, 1.6, 2.0],
    "history_inc": [0.5, 1.0, 2.0],
    "max_iterations": [20, 40, 60],
}


def _combos(grid: dict[str, list]) -> list[RouterParams]:
    keys = list(grid)
    return [
        replace(DEFAULT, **dict(zip(keys, vals)))
        for vals in product(*grid.values())
    ]


def sweep(grid: dict[str, list] | None = None,
          scenarios: list[str] | None = None) -> list[tuple[RouterParams, list[RouteResult]]]:
    """Run every parameter combo across every scenario.

    Returns ``[(params, [RouteResult, ...]), ...]`` sorted best-first by the
    summed score over all scenarios (combos that fail any scenario sink to
    the bottom).
    """
    grid = grid or DEFAULT_GRID
    scenarios = scenarios or list(SCENARIOS)
    out = []
    for params in _combos(grid):
        results = [run(s, params) for s in scenarios]
        out.append((params, results))
    out.sort(key=lambda pr: sum(r.score() for r in pr[1]))
    return out


# ── Reporting ───────────────────────────────────────────────────────


def _print_baseline(scenarios: list[str], params: RouterParams) -> None:
    print(f"Baseline params: {params}\n")
    cols = ("scenario", "ok", "seg", "len", "jmp", "bend", "iter", "ms")
    print(f"{cols[0]:<10}{cols[1]:<4}{cols[2]:>5}{cols[3]:>6}"
          f"{cols[4]:>5}{cols[5]:>6}{cols[6]:>6}{cols[7]:>8}")
    print("-" * 50)
    for name in scenarios:
        r = run(name, params)
        ok = "✓" if r.ok else "✗"
        print(f"{name:<10}{ok:<4}{r.segments:>5}{r.length:>6}"
              f"{r.jumpers:>5}{r.bends:>6}{r.iterations:>6}{r.time_ms:>8.1f}")
        if not r.ok:
            print(f"           └─ {r.error}")


def _print_sweep(grid: dict[str, list], scenarios: list[str], top: int) -> None:
    ranked = sweep(grid, scenarios)
    swept = sorted(grid)
    print(f"Swept {len(ranked)} combos over {', '.join(scenarios)} "
          f"(knobs: {', '.join(swept)})\n")
    print(f"{'rank':<5}{'score':>8}  {'failed':>7}  params")
    print("-" * 70)
    for i, (params, results) in enumerate(ranked[:top], 1):
        total = sum(r.score() for r in results)
        n_fail = sum(1 for r in results if not r.ok)
        knobs = ", ".join(f"{k}={getattr(params, k)}" for k in swept)
        score_s = "FAIL" if n_fail else f"{total:.1f}"
        print(f"{i:<5}{score_s:>8}  {n_fail:>7}  {knobs}")

    best = ranked[0][0]
    print(f"\nBest: {best}")
    _print_baseline(scenarios, best)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sweep", action="store_true",
                    help="grid-search DEFAULT_GRID instead of a baseline table")
    ap.add_argument("--top", type=int, default=10,
                    help="how many ranked combos to show in --sweep")
    ap.add_argument("--scenarios", nargs="*", default=None,
                    help="subset of scenarios to run (default: all)")
    ap.add_argument("--knobs", nargs="*", default=None,
                    help="subset of DEFAULT_GRID knobs to sweep; the rest "
                         "keep their shipped default (default: all)")
    args = ap.parse_args()

    scenarios = args.scenarios or list(SCENARIOS)
    for s in scenarios:
        if s not in SCENARIOS:
            ap.error(f"unknown scenario {s!r}; choose from {list(SCENARIOS)}")

    grid = DEFAULT_GRID
    if args.knobs:
        for k in args.knobs:
            if k not in DEFAULT_GRID:
                ap.error(f"unknown knob {k!r}; choose from {list(DEFAULT_GRID)}")
        grid = {k: v for k, v in DEFAULT_GRID.items() if k in args.knobs}

    if args.sweep:
        _print_sweep(grid, scenarios, args.top)
    else:
        _print_baseline(scenarios, DEFAULT)


if __name__ == "__main__":
    main()
