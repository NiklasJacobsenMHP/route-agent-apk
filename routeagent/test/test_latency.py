"""
Performance regression tests for Orchestrator latency bounds.

Validates:
- Single-pass (zero reshaping iterations) completes in < 10 s (R8.1)
- Full-reshape (2 iterations) completes in < 25 s (R8.2)

These tests use mocked HERE responses with realistic network delays
(asyncio.sleep) to verify that the orchestrator's control flow does not
add excessive overhead beyond the mocked HERE response times.

Requirements: R8.1, R8.2
Design reference: Testing Strategy / Latency
"""

from __future__ import annotations

import asyncio
import sys
import os
import time
from unittest.mock import patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import SCORE_THRESHOLD, Weights
from models import Candidate, RouteSummary, ScoredCandidate
from orchestrator import Orchestrator
from scorer import RouteScorer
from here_client import HereClient


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

_BLEND_WEIGHTS = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)

# Points with high curvature → high score (will exceed threshold for single-pass)
_POINTS_CURVY = [
    (48.0, 8.0),
    (48.01, 8.02),
    (48.0, 8.04),
    (48.01, 8.06),
    (48.0, 8.08),
    (48.01, 8.10),
]

# Points with low curvature → low score (will trigger reshaping)
_POINTS_STRAIGHT = [(48.0, 8.0), (48.001, 8.001), (48.002, 8.002)]

# Simulated network delay per HERE route call (seconds)
_MOCK_LATENCY_S = 2.0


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


# ---------------------------------------------------------------------------
# Mock HereClient with realistic delays
# ---------------------------------------------------------------------------


class DelayedHereClient:
    """Mock HereClient that introduces asyncio.sleep delays to simulate network latency."""

    def __init__(
        self,
        delay_s: float = _MOCK_LATENCY_S,
        generation_candidate: Candidate | None = None,
        reshaping_candidate: Candidate | None = None,
    ) -> None:
        self._delay_s = delay_s
        self._generation_candidate = generation_candidate or _make_candidate(
            points=_POINTS_CURVY, length_m=5000
        )
        self._reshaping_candidate = reshaping_candidate or _make_candidate(
            points=_POINTS_STRAIGHT, length_m=10000
        )
        self.call_count = 0

    async def route(
        self,
        origin: str,
        dest: str,
        via: list[str] | None = None,
        alternatives: int = 0,
        avoid_features: list[str] | None = None,
        routing_mode: str | None = None,
    ) -> list[Candidate]:
        """Simulate a HERE route call with network delay."""
        self.call_count += 1
        await asyncio.sleep(self._delay_s)

        if via is None:
            # Generation pass
            return [self._generation_candidate]
        else:
            # Reshaping pass
            return [self._reshaping_candidate]

    async def landuse(self, lat: float = 0, lng: float = 0, radius_m: int = 500, categories: str | None = None):
        """Return unavailable result for nature queries."""
        from models import LandUseResult
        return LandUseResult.unavailable()


# ---------------------------------------------------------------------------
# Tests: Latency bounds
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_pass_completes_under_10s():
    """Single-pass request (zero reshaping) completes in < 10 s (R8.1).

    Setup:
    - Mock HereClient with ~2s delay per route call
    - Generation candidate scores above threshold → no reshaping triggered
    - Only 1 HERE call is made (generation pass)
    - Expected wall time: ~2s (1 call × 2s) + orchestrator overhead
    - Assert total elapsed < 10s
    """
    # High-scoring candidate: short route with many curves → high curvature score
    high_scoring_candidate = _make_candidate(
        polyline="high_score_polyline",
        points=_POINTS_CURVY,
        length_m=1000,  # short route with curves → high curvature/km
    )

    delayed_client = DelayedHereClient(
        delay_s=_MOCK_LATENCY_S,
        generation_candidate=high_scoring_candidate,
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=delayed_client,
        scorer=scorer,
        score_threshold=0.1,  # very low threshold so generation pass exceeds it
    )

    start = time.monotonic()

    with patch("orchestrator.decode_into_candidate", return_value=high_scoring_candidate):
        result = await orchestrator.run(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    elapsed = time.monotonic() - start

    # Verify it was indeed a single-pass (no reshaping)
    assert isinstance(result, ScoredCandidate)
    assert delayed_client.call_count == 1, (
        f"Expected 1 HERE call (single-pass), got {delayed_client.call_count}"
    )

    # R8.1: single-pass must complete in < 10 seconds
    assert elapsed < 10.0, (
        f"Single-pass took {elapsed:.2f}s, exceeds 10s budget (R8.1)"
    )


@pytest.mark.asyncio
async def test_full_reshape_completes_under_25s():
    """Full-reshape request (2 iterations) completes in < 25 s (R8.2).

    Setup:
    - Mock HereClient with ~2s delay per route call
    - Generation candidate scores below threshold → reshaping triggered
    - Reshaping candidates also score below threshold → 2 iterations consumed
    - Total HERE calls: 1 (generation) + 2 (reshaping) = 3
    - Expected wall time: ~6s (3 calls × 2s) + orchestrator overhead
    - Assert total elapsed < 25s
    """
    # Low-scoring candidate for generation pass (below threshold)
    low_scoring_candidate = _make_candidate(
        polyline="low_score_polyline",
        points=_POINTS_STRAIGHT,
        length_m=50000,  # long straight route → very low curvature/km
    )

    # Reshaping candidate also scores low (never reaches threshold)
    reshaping_candidate = _make_candidate(
        polyline="reshaped_polyline",
        points=_POINTS_STRAIGHT,
        length_m=40000,
    )

    delayed_client = DelayedHereClient(
        delay_s=_MOCK_LATENCY_S,
        generation_candidate=low_scoring_candidate,
        reshaping_candidate=reshaping_candidate,
    )

    scorer = RouteScorer()
    orchestrator = Orchestrator(
        here_client=delayed_client,
        scorer=scorer,
        score_threshold=0.9,  # high threshold — low-scoring candidates won't reach it
        max_iters=2,
    )

    # Track decode calls to return appropriate candidates
    decode_calls = [0]

    def mock_decode(raw_candidate):
        decode_calls[0] += 1
        if decode_calls[0] == 1:
            return low_scoring_candidate
        return reshaping_candidate

    start = time.monotonic()

    with patch("orchestrator.decode_into_candidate", side_effect=mock_decode):
        result = await orchestrator.run(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    elapsed = time.monotonic() - start

    # Verify reshaping was triggered (generation + 2 reshaping iterations = 3 calls)
    assert isinstance(result, ScoredCandidate)
    assert delayed_client.call_count == 3, (
        f"Expected 3 HERE calls (1 gen + 2 reshape), got {delayed_client.call_count}"
    )

    # R8.2: full-reshape must complete in < 25 seconds
    assert elapsed < 25.0, (
        f"Full-reshape took {elapsed:.2f}s, exceeds 25s budget (R8.2)"
    )
