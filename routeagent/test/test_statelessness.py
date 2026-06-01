"""
Unit tests for Orchestrator statelessness (Property 6).

Validates: Requirements 11.1, 11.2

Verifies that:
- Identical input fields produce identical responses regardless of intervening
  requests (R11.2).
- No per-request state is read or written between calls (R11.1).
- The Orchestrator has no instance-level mutable state that persists between
  run() calls.

The HereClient is mocked to return deterministic results for given inputs,
isolating the statelessness property from network variability.
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Candidate, RouteSummary, ScoredCandidate
from orchestrator import Orchestrator
from scorer import RouteScorer


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

_POLYLINE_A = "BFoz5xJ67i1B1B7PB7PB"
_POLYLINE_B = "BFoz5xJ67i1B1B7PB7PBxxx"

_POINTS_A = [(48.0, 8.0), (48.001, 8.001), (48.002, 8.002)]
_POINTS_B = [(49.0, 9.0), (49.01, 9.02), (49.0, 9.04)]

_BLEND_WEIGHTS = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
_FUN_WEIGHTS = Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15)


def _make_candidate(polyline: str, points: list[tuple[float, float]], length_m: int = 10000) -> Candidate:
    """Create a Candidate with pre-decoded points."""
    return Candidate(
        polyline=polyline,
        points=points,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )


def _deterministic_here_client(mapping: dict[tuple[str, str], list[Candidate]]) -> AsyncMock:
    """Create a mock HereClient that returns deterministic results based on (origin, dest).

    Args:
        mapping: Dict from (origin, dest) to the list of Candidate objects to return.
    """
    mock_client = AsyncMock()

    async def route_side_effect(origin: str, dest: str, **kwargs) -> list[Candidate]:
        key = (origin, dest)
        if key in mapping:
            return mapping[key]
        raise ValueError(f"Unexpected route call: {key}")

    mock_client.route = AsyncMock(side_effect=route_side_effect)
    return mock_client


def _deterministic_decode(candidate_map: dict[str, Candidate]):
    """Return a decode function that maps polyline → pre-decoded Candidate."""
    def decode(c: Candidate) -> Candidate:
        if c.polyline in candidate_map:
            return candidate_map[c.polyline]
        return c
    return decode


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_identical_requests_produce_identical_responses():
    """Issue the same request twice through the Orchestrator; assert responses are identical.

    Validates: Requirements 11.1, 11.2
    """
    decoded_a = _make_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)
    raw_a = _make_candidate(_POLYLINE_A, [], length_m=10000)

    route_mapping = {
        ("48.0,8.0", "48.1,8.1"): [raw_a],
    }
    mock_client = _deterministic_here_client(route_mapping)
    scorer = RouteScorer()

    decode_map = {_POLYLINE_A: decoded_a}

    with patch("orchestrator.decode_into_candidate", side_effect=_deterministic_decode(decode_map)):
        orchestrator = Orchestrator(
            here_client=mock_client,
            scorer=scorer,
            score_threshold=0.99,  # High threshold to keep test simple (no reshaping)
        )

        # First request
        result_1 = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

        # Second identical request
        result_2 = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    # Both must be ScoredCandidates
    assert isinstance(result_1, ScoredCandidate)
    assert isinstance(result_2, ScoredCandidate)

    # Responses must be identical
    assert result_1.scores == result_2.scores
    assert result_1.candidate.polyline == result_2.candidate.polyline
    assert result_1.degraded == result_2.degraded


@pytest.mark.asyncio
async def test_interleaved_requests_dont_affect_results():
    """Issue request A, then request B (different params), then request A again.

    Assert both A responses are identical — intervening request B does not
    pollute state.

    Validates: Requirements 11.1, 11.2
    """
    decoded_a = _make_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)
    decoded_b = _make_candidate(_POLYLINE_B, _POINTS_B, length_m=8000)
    raw_a = _make_candidate(_POLYLINE_A, [], length_m=10000)
    raw_b = _make_candidate(_POLYLINE_B, [], length_m=8000)

    route_mapping = {
        ("48.0,8.0", "48.1,8.1"): [raw_a],
        ("49.0,9.0", "49.1,9.1"): [raw_b],
    }
    mock_client = _deterministic_here_client(route_mapping)
    scorer = RouteScorer()

    decode_map = {_POLYLINE_A: decoded_a, _POLYLINE_B: decoded_b}

    with patch("orchestrator.decode_into_candidate", side_effect=_deterministic_decode(decode_map)):
        orchestrator = Orchestrator(
            here_client=mock_client,
            scorer=scorer,
            score_threshold=0.99,
        )

        # Request A (first time)
        result_a1 = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

        # Request B (different origin/dest and weights)
        result_b = await orchestrator.generation_pass(
            origin="49.0,9.0",
            dest="49.1,9.1",
            weights=_FUN_WEIGHTS,
        )

        # Request A (second time — identical to first)
        result_a2 = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

    # Both A responses must be identical
    assert isinstance(result_a1, ScoredCandidate)
    assert isinstance(result_a2, ScoredCandidate)
    assert result_a1.scores == result_a2.scores
    assert result_a1.candidate.polyline == result_a2.candidate.polyline
    assert result_a1.degraded == result_a2.degraded

    # B should be different from A (sanity check that the mock is working)
    assert isinstance(result_b, ScoredCandidate)
    assert result_b.candidate.polyline != result_a1.candidate.polyline


@pytest.mark.asyncio
async def test_no_shared_state_between_requests():
    """Verify the Orchestrator has no instance-level mutable state that persists
    between run() calls.

    Inspects the Orchestrator's instance attributes to confirm none are mutable
    containers that accumulate data across calls.

    Validates: Requirements 11.1
    """
    decoded_a = _make_candidate(_POLYLINE_A, _POINTS_A, length_m=10000)
    raw_a = _make_candidate(_POLYLINE_A, [], length_m=10000)

    route_mapping = {
        ("48.0,8.0", "48.1,8.1"): [raw_a],
    }
    mock_client = _deterministic_here_client(route_mapping)
    scorer = RouteScorer()

    decode_map = {_POLYLINE_A: decoded_a}

    with patch("orchestrator.decode_into_candidate", side_effect=_deterministic_decode(decode_map)):
        orchestrator = Orchestrator(
            here_client=mock_client,
            scorer=scorer,
            score_threshold=0.99,
        )

        # Snapshot instance attributes before any call
        attrs_before = {k: v for k, v in orchestrator.__dict__.items()}

        # Execute a request
        await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
        )

        # Snapshot instance attributes after the call
        attrs_after = {k: v for k, v in orchestrator.__dict__.items()}

    # No new attributes should have been added
    assert set(attrs_before.keys()) == set(attrs_after.keys()), (
        f"New attributes added after run(): {set(attrs_after.keys()) - set(attrs_before.keys())}"
    )

    # Existing attributes should not have mutated (same values)
    for key in attrs_before:
        assert attrs_before[key] is attrs_after[key], (
            f"Attribute '{key}' was mutated between calls — "
            f"before: {attrs_before[key]!r}, after: {attrs_after[key]!r}"
        )
