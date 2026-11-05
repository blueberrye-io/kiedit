"""Smoke tests for the router tuning harness (bench/route_bench.py)."""

from bench.route_bench import (
    DEFAULT,
    SCENARIOS,
    RouteResult,
    RouterParams,
    run,
    sweep,
)


def test_all_scenarios_route_with_defaults():
    """Every benchmark must route with the shipped defaults."""
    for name in SCENARIOS:
        result = run(name, DEFAULT)
        assert result.ok, f"{name} failed: {result.error}"
        assert result.segments > 0
        assert result.length > 0
        assert result.iterations >= 1


def test_metrics_are_collected():
    r = run("crossing", DEFAULT)
    # The 3x3 forced crossing needs exactly one jumper.
    assert r.jumpers == 1
    assert r.score() < float("inf")


def test_failure_scores_infinite():
    bad = RouteResult("x", ok=False, error="boom")
    assert bad.score() == float("inf")


def test_sweep_ranks_best_first():
    grid = {"via_penalty": [4.0, 6.0], "pfac_mult": [1.6, 2.0]}
    ranked = sweep(grid, scenarios=["crossing", "corridor"])
    assert len(ranked) == 4
    scores = [sum(r.score() for r in results) for _, results in ranked]
    assert scores == sorted(scores)  # best (lowest) first
    assert isinstance(ranked[0][0], RouterParams)


def test_params_default_matches_router():
    """RouterParams() defaults must match the router's own defaults."""
    from kiedit.core.model.project import Project
    from kiedit.core.library.boards.generic import make_generic
    from kiedit.core.router import Router

    p = RouterParams()
    r = Router(make_generic(3, 3))
    assert (p.bend_penalty, p.via_penalty, p.pfac0, p.pfac_mult,
            p.history_inc, p.max_iterations) == (
        r.bend_penalty, r.via_penalty, r.pfac0, r.pfac_mult,
        r.history_inc, r.max_iterations,
    )
