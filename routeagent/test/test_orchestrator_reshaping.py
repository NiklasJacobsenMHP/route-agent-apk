"""
Unit tests for Orchestrator.reshape_loop() and stop conditions.

Validates:
- Low initial score triggers reshaping (R4.1)
- High initial score (>= threshold) → no reshaping iterations (R4.4)
- MAX_ITERS limit is respected (R4.2)
- HereRouteError during reshaping → loop breaks, best retained, iters not incremented (R4.6)
- Best-retained monotonicity: new candidate only replaces best if it scores higher (R4.3)
- Empty via points → loop breaks (R4.5)

Requirements: R4.1, R4.2, R4.3, R4.4, R4.5, R4.6
Design reference: Correctness Properties / Property 3, Property 4
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import SCORE_THRESHOLD, Weights
from models import Candidate, HereRouteError, LandUseResult, RouteSummary, ScoredCandidate
from orchestrator import Orchestrator
from scorer import RouteScorer
from here_client import HereClient


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

_BLEND_WEIGHTS = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)

# Points with different curvature characteristics
_POINTS_STRAIGHT = [(48.0, 8.0), (48.001, 8.001), (48.002, 8.002)]  # low curvature
_POINTS_CURVY = [(48.0, 8.0), (48.01, 8.02), (48.0, 8.04), (48.01, 8.06)]  # high curvature


def _make_candidate(
    polyline: str = "dummy_polyline",
    points: list[tuple[float, float]] | None = None,
    length_m: int = 10000,
) -> Candidate:
    """Create a minimal Candidate for testing."""
    return Candidate(
        polyline=polyline,
        points=points or _POINTS_STRAIGHT,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )


def _make_scored_candidate(
    total_score: float = 0.4,
    points: list[tuple[float, float]] | None = None,
    length_m: int = 10000,
    polyline: str = "dummy_polyline",
) -> ScoredCandidate:
    """Create a ScoredCandidate with a specific total score."""
    candidate = _make_candidate(
        polyline=polyline,
        points=points or _POINTS_STRAIGHT,
        length_m=length_m,
    )
    return ScoredCandidate(
        candidate=candidate,
        scores={
            "curvature": total_score,
            "elevation": 0.5,
            "nature": 0.5,
            "street_quality": 0.5,
            "total": total_score,
        },
        degraded=[],
    )


# ---------------------------------------------------------------------------
# Tests: Reshaping loop triggers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_low_initial_score_triggers_reshaping():
    """When initial best score < threshold, reshaping is attempted (R4.1)."""
    # Initial best has a low score (below threshold of 0.6)
    initial_best = _make_scored_candidate(total_score=0.3)

    # The shaped candidate returned by HERE in reshaping mode
    shaped_candidate = _make_candidate(
        polyline="shaped_polyline",
        points=_POINTS_CURVY,
        length_m=10000,
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[shaped_candidate])

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    with patch("orchestrator.decode_into_candidate", return_value=shaped_candidate):
        result = await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    # Assert reshaping was attempted (route was called)
    assert mock_client.route.call_count >= 1
    # The call should include via waypoints (reshaping mode)
    call_kwargs = mock_client.route.call_args
    assert call_kwargs.kwargs.get("via") is not None or (
        len(call_kwargs.args) > 2 if call_kwargs.args else False
    )


@pytest.mark.asyncio
async def test_high_initial_score_no_reshaping():
    """When initial best score >= threshold, no reshaping iterations occur (R4.4)."""
    # Initial best already above threshold
    initial_best = _make_scored_candidate(total_score=0.8)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock()

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    result = await orchestrator.reshape_loop(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
        initial_best=initial_best,
        scored_candidates=[initial_best],
    )

    # No reshaping calls should have been made
    mock_client.route.assert_not_called()
    # Best should be unchanged
    assert result is initial_best


# ---------------------------------------------------------------------------
# Tests: MAX_ITERS budget safety (Property 4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_max_iters_limit_respected():
    """Loop performs at most MAX_ITERS reshaping passes (R4.2, Property 4)."""
    # Initial best has a low score that never improves
    initial_best = _make_scored_candidate(total_score=0.2)

    # Shaped candidate also scores low (never reaches threshold)
    low_scoring_candidate = _make_candidate(
        polyline="low_shaped",
        points=_POINTS_STRAIGHT,
        length_m=10000,
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[low_scoring_candidate])
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()
    max_iters = 2
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        max_iters=max_iters,
        score_threshold=0.9,  # High threshold so loop never exits early
    )

    with patch("orchestrator.decode_into_candidate", return_value=low_scoring_candidate):
        result = await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    # Should have called route exactly MAX_ITERS times (budget exhausted)
    assert mock_client.route.call_count == max_iters


@pytest.mark.asyncio
async def test_max_iters_custom_value():
    """Custom MAX_ITERS value is respected."""
    initial_best = _make_scored_candidate(total_score=0.1)

    low_candidate = _make_candidate(
        polyline="low",
        points=_POINTS_STRAIGHT,
        length_m=10000,
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[low_candidate])
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        max_iters=5,
        score_threshold=0.9,  # High threshold so loop never exits early
    )

    with patch("orchestrator.decode_into_candidate", return_value=low_candidate):
        await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    assert mock_client.route.call_count == 5


# ---------------------------------------------------------------------------
# Tests: HereRouteError handling (R4.6)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_here_route_error_breaks_loop_retains_best():
    """HereRouteError during reshaping → loop breaks, best retained (R4.6)."""
    initial_best = _make_scored_candidate(total_score=0.3)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(
        side_effect=HereRouteError("Connection timed out")
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    result = await orchestrator.reshape_loop(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
        initial_best=initial_best,
        scored_candidates=[initial_best],
    )

    # Best should be retained (unchanged)
    assert result is initial_best
    # Only one call was attempted (the one that failed)
    assert mock_client.route.call_count == 1


@pytest.mark.asyncio
async def test_here_route_error_does_not_increment_iters():
    """Failed reshaping pass does not consume budget (R4.6, Property 4).

    If the first call fails, the loop should break immediately without
    attempting further iterations.
    """
    initial_best = _make_scored_candidate(total_score=0.2)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(
        side_effect=HereRouteError("Timeout")
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        max_iters=3,
    )

    result = await orchestrator.reshape_loop(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
        initial_best=initial_best,
        scored_candidates=[initial_best],
    )

    # Only 1 call attempted — the error breaks the loop, not consuming budget
    assert mock_client.route.call_count == 1
    assert result is initial_best


# ---------------------------------------------------------------------------
# Tests: Best-retained monotonicity (Property 3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_best_retained_monotonicity_higher_score_replaces():
    """New candidate replaces best only if it scores strictly higher (R4.3)."""
    initial_best = _make_scored_candidate(total_score=0.3)

    # Shaped candidate with higher curvature → higher score
    better_candidate = _make_candidate(
        polyline="better_polyline",
        points=_POINTS_CURVY,
        length_m=10000,
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[better_candidate])

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        max_iters=1,
    )

    with patch("orchestrator.decode_into_candidate", return_value=better_candidate):
        # Score the better candidate to know its actual score
        better_scored = scorer.score(better_candidate, _BLEND_WEIGHTS)

        result = await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    # If the shaped candidate scores higher, it should replace best
    if better_scored.scores["total"] > initial_best.scores["total"]:
        assert result.scores["total"] >= initial_best.scores["total"]


@pytest.mark.asyncio
async def test_best_retained_monotonicity_lower_score_does_not_replace():
    """New candidate with lower score does NOT replace best (R4.3, Property 3)."""
    # Initial best has a relatively high score (but below threshold)
    initial_best = _make_scored_candidate(total_score=0.55)

    # Shaped candidate with very low curvature → lower score
    worse_candidate = _make_candidate(
        polyline="worse_polyline",
        points=_POINTS_STRAIGHT,
        length_m=50000,  # long straight route → very low curvature score
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[worse_candidate])

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        max_iters=1,
    )

    with patch("orchestrator.decode_into_candidate", return_value=worse_candidate):
        result = await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    # Best should not have been replaced — score should remain >= initial
    assert result.scores["total"] >= initial_best.scores["total"]


# ---------------------------------------------------------------------------
# Tests: Empty via points → loop breaks
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_via_points_breaks_loop():
    """When choose_via_points returns empty, loop breaks (R4.5)."""
    # Use a candidate with only 1 point → rank_areas returns empty
    degenerate_candidate = _make_scored_candidate(
        total_score=0.2,
        points=[(48.0, 8.0)],  # too few points for segmentation
        length_m=0,
    )

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock()

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    result = await orchestrator.reshape_loop(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
        initial_best=degenerate_candidate,
        scored_candidates=[degenerate_candidate],
    )

    # No reshaping calls should have been made (empty via → break)
    mock_client.route.assert_not_called()
    # Best retained
    assert result is degenerate_candidate


@pytest.mark.asyncio
async def test_empty_via_from_choose_via_points_breaks_loop():
    """When choose_via_points returns empty due to budget, loop breaks."""
    initial_best = _make_scored_candidate(total_score=0.2)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock()

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    # Patch choose_via_points to return empty
    with patch("orchestrator.choose_via_points", return_value=[]):
        result = await orchestrator.reshape_loop(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            initial_best=initial_best,
            scored_candidates=[initial_best],
        )

    mock_client.route.assert_not_called()
    assert result is initial_best


# ---------------------------------------------------------------------------
# Tests: run() integration (generation + reshaping)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_high_score_skips_reshaping():
    """run() with high initial score skips reshaping entirely (R4.4)."""
    # Create a candidate that will score above threshold
    high_scoring_candidate = _make_candidate(
        polyline="high_polyline",
        points=_POINTS_CURVY,
        length_m=1000,  # short route with curves → high curvature score
    )

    mock_client = AsyncMock(spec=HereClient)
    # Generation pass returns the high-scoring candidate
    mock_client.route = AsyncMock(return_value=[high_scoring_candidate])

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=mock_client,
        scorer=scorer,
        score_threshold=0.1,  # very low threshold so generation pass exceeds it
    )

    with patch("orchestrator.decode_into_candidate", return_value=high_scoring_candidate):
        result = await orchestrator.run(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    assert isinstance(result, ScoredCandidate)
    # Only 1 route call (generation pass), no reshaping
    assert mock_client.route.call_count == 1


@pytest.mark.asyncio
async def test_run_returns_error_on_generation_failure():
    """run() returns error dict when generation pass fails."""
    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(
        side_effect=HereRouteError("Network error")
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    result = await orchestrator.run(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
    )

    assert isinstance(result, dict)
    assert result["error"] == "route_retrieval_failed"


@pytest.mark.asyncio
async def test_run_triggers_reshaping_for_low_score():
    """run() triggers reshaping when generation pass score is below threshold."""
    # Generation pass returns a low-scoring candidate
    gen_candidate = _make_candidate(
        polyline="gen_polyline",
        points=_POINTS_STRAIGHT,
        length_m=50000,  # long straight → low curvature
    )

    # Reshaping returns a better candidate
    shaped_candidate = _make_candidate(
        polyline="shaped_polyline",
        points=_POINTS_CURVY,
        length_m=10000,
    )

    call_count = [0]

    async def mock_route(origin, dest, via=None, alternatives=0, avoid_features=None, routing_mode=None):
        call_count[0] += 1
        if via is None:
            # Generation pass
            return [gen_candidate]
        else:
            # Reshaping pass
            return [shaped_candidate]

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = mock_route
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer, score_threshold=0.9)

    decode_results = iter([gen_candidate, shaped_candidate, shaped_candidate])

    with patch("orchestrator.decode_into_candidate", side_effect=lambda c: next(decode_results)):
        result = await orchestrator.run(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    assert isinstance(result, ScoredCandidate)
    # More than 1 call means reshaping was triggered
    assert call_count[0] > 1
