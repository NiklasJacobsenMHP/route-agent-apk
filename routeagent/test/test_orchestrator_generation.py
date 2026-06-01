"""
Unit tests for Orchestrator.generation_pass().

Validates:
- Best candidate is selected by highest total score (R3.2)
- All candidates are decoded and scored (R3.1)
- HereRouteError returns a structured error response (R2.3)
- Correct number of alternatives requested (R2.1)

Requirements: R2.1, R2.2, R2.3, R3.1, R3.2
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Candidate, HereRouteError, LandUseResult, RouteSummary, ScoredCandidate, Span
from orchestrator import Orchestrator
from scorer import RouteScorer
from here_client import HereClient


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

# A simple valid HERE Flexible Polyline for testing.
# This encodes a short 3-point path (roughly: straight line).
# We'll mock decode_into_candidate to avoid needing real polylines.
_POLYLINE_A = "BFoz5xJ67i1B1B7PB7PB"
_POLYLINE_B = "BFoz5xJ67i1B1B7PB7PBxxx"
_POLYLINE_C = "BFoz5xJ67i1B1B7PB7PByyy"


def _make_candidate(polyline: str, length_m: int = 10000) -> Candidate:
    """Create a minimal Candidate for testing."""
    return Candidate(
        polyline=polyline,
        points=[],  # Will be populated by decode_into_candidate
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )


def _make_decoded_candidate(
    polyline: str,
    points: list[tuple[float, float]],
    length_m: int = 10000,
) -> Candidate:
    """Create a Candidate with points already decoded."""
    return Candidate(
        polyline=polyline,
        points=points,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )


# Three sets of points with different curvature characteristics:
# - A: straight line (low curvature → low score)
# - B: moderate curves
# - C: sharp zigzag (high curvature → high score)
_POINTS_A = [(48.0, 8.0), (48.001, 8.001), (48.002, 8.002)]  # straight
_POINTS_B = [(48.0, 8.0), (48.001, 8.002), (48.002, 8.001)]  # moderate turn
_POINTS_C = [(48.0, 8.0), (48.01, 8.02), (48.0, 8.04)]       # sharp zigzag


_BLEND_WEIGHTS = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generation_pass_selects_best_candidate():
    """Mock HereClient returns 3 candidates → assert best total score is selected."""
    # Arrange: 3 candidates with different polylines
    raw_candidates = [
        _make_candidate(_POLYLINE_A, length_m=10000),
        _make_candidate(_POLYLINE_B, length_m=10000),
        _make_candidate(_POLYLINE_C, length_m=10000),
    ]

    decoded_candidates = [
        _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=10000),
        _make_decoded_candidate(_POLYLINE_B, _POINTS_B, length_m=10000),
        _make_decoded_candidate(_POLYLINE_C, _POINTS_C, length_m=10000),
    ]

    # Mock HereClient.route to return our raw candidates
    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()

    # Mock decode_into_candidate to return our pre-decoded candidates
    decode_calls = iter(decoded_candidates)

    with patch("orchestrator.decode_into_candidate", side_effect=lambda c: next(decode_calls)):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        result = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    # Assert: result is a ScoredCandidate (not an error dict)
    assert isinstance(result, ScoredCandidate)

    # The best candidate should have the highest total score.
    # Score all candidates manually to verify:
    all_scores = []
    for dc in decoded_candidates:
        sc = scorer.score(dc, _BLEND_WEIGHTS)
        all_scores.append(sc.scores["total"])

    expected_best_idx = all_scores.index(max(all_scores))
    assert result.candidate.polyline == decoded_candidates[expected_best_idx].polyline
    assert result.scores["total"] == max(all_scores)


@pytest.mark.asyncio
async def test_generation_pass_returns_error_on_here_route_error():
    """HereClient raises HereRouteError → structured error dict returned."""
    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(
        side_effect=HereRouteError("Connection timed out after 10s")
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

    result = await orchestrator.generation_pass(
        origin="48.0,8.0",
        dest="48.1,8.1",
        weights=_BLEND_WEIGHTS,
    )

    # Assert: structured error response
    assert isinstance(result, dict)
    assert result["error"] == "route_retrieval_failed"
    assert "Connection timed out" in result["message"]


@pytest.mark.asyncio
async def test_generation_pass_decodes_and_scores_all_candidates():
    """All candidates are decoded and scored (not just the best)."""
    raw_candidates = [
        _make_candidate(_POLYLINE_A, length_m=10000),
        _make_candidate(_POLYLINE_B, length_m=10000),
        _make_candidate(_POLYLINE_C, length_m=10000),
    ]

    decoded_candidates = [
        _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=10000),
        _make_decoded_candidate(_POLYLINE_B, _POINTS_B, length_m=10000),
        _make_decoded_candidate(_POLYLINE_C, _POINTS_C, length_m=10000),
    ]

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    # Track how many times score() is called
    scorer = RouteScorer()
    original_score = scorer.score
    score_call_count = 0

    def counting_score(*args, **kwargs):
        nonlocal score_call_count
        score_call_count += 1
        return original_score(*args, **kwargs)

    scorer.score = counting_score

    decode_calls = iter(decoded_candidates)
    decode_call_count = 0

    def counting_decode(c):
        nonlocal decode_call_count
        decode_call_count += 1
        return next(decode_calls)

    with patch("orchestrator.decode_into_candidate", side_effect=counting_decode):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        result = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    # All 3 candidates should be decoded and scored
    assert decode_call_count == 3
    assert score_call_count == 3
    assert isinstance(result, ScoredCandidate)


@pytest.mark.asyncio
async def test_generation_pass_requests_alternatives_6():
    """HereClient.route is called with alternatives=6 (R2.1)."""
    raw_candidates = [_make_candidate(_POLYLINE_A, length_m=10000)]
    decoded = _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()

    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    # Assert route was called with alternatives=6 and no via (no stopovers)
    mock_client.route.assert_called_once_with(
        origin="48.0,8.0",
        dest="48.1,8.1",
        via=None,
        alternatives=6,
        avoid_features=None,
        routing_mode=None,
    )


@pytest.mark.asyncio
async def test_generation_pass_returned_scored_candidate_has_highest_total():
    """The returned ScoredCandidate has the highest total score among all candidates."""
    # Use candidates with very different curvature to ensure different scores
    raw_candidates = [
        _make_candidate(_POLYLINE_A, length_m=5000),
        _make_candidate(_POLYLINE_B, length_m=5000),
        _make_candidate(_POLYLINE_C, length_m=5000),
    ]

    # Points C has the sharpest turns → highest curvature score
    decoded_candidates = [
        _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=5000),
        _make_decoded_candidate(_POLYLINE_B, _POINTS_B, length_m=5000),
        _make_decoded_candidate(_POLYLINE_C, _POINTS_C, length_m=5000),
    ]

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()

    decode_calls = iter(decoded_candidates)

    with patch("orchestrator.decode_into_candidate", side_effect=lambda c: next(decode_calls)):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        result = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    assert isinstance(result, ScoredCandidate)

    # Manually score all to confirm the result is the best
    all_scored = []
    for dc in decoded_candidates:
        sc = scorer.score(dc, _BLEND_WEIGHTS)
        all_scored.append(sc)

    max_total = max(sc.scores["total"] for sc in all_scored)
    assert result.scores["total"] == max_total


@pytest.mark.asyncio
async def test_generation_pass_with_elevation_data():
    """Elevation data is passed through to the scorer when provided."""
    raw_candidates = [_make_candidate(_POLYLINE_A, length_m=10000)]
    decoded = _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()
    elevation_data = [100.0, 105.0, 110.0]  # 3 points matching _POINTS_A

    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        result = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            elevation_data=elevation_data,
        )

    assert isinstance(result, ScoredCandidate)
    # With elevation data provided, elevation should NOT be in degraded
    assert "elevation" not in result.degraded


@pytest.mark.asyncio
async def test_generation_pass_without_elevation_data_degrades():
    """Without elevation data, the elevation axis is degraded to 0.5."""
    raw_candidates = [_make_candidate(_POLYLINE_A, length_m=10000)]
    decoded = _make_decoded_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=raw_candidates)
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    scorer = RouteScorer()

    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)
        result = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            elevation_data=None,
        )

    assert isinstance(result, ScoredCandidate)
    # Without elevation data, elevation should be degraded
    assert "elevation" in result.degraded
    assert result.scores["elevation"] == 0.5
