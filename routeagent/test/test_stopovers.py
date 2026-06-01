"""
Unit tests for mandatory user-stopover handling.

Validates that user stopovers:
- Are merged with shaping via-points and ordered along the origin→dest corridor
  (so the route flows forward instead of doubling back), while keeping the
  driver's stop order intact.
- Leave shaping behaviour unchanged when there are no stopovers.
- Are passed to HERE as via-points by the orchestrator's generation pass, so the
  route is forced through them.
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Candidate, LandUseResult, RouteSummary
from orchestrator import Orchestrator, _combine_stopovers_with_via
from scorer import RouteScorer
from here_client import HereClient


_BLEND_WEIGHTS = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)


def _decoded(points, length_m=10000):
    return Candidate(
        polyline="BFoz5xJ67i1B1B7PB7PB",
        points=points,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )


# ---------------------------------------------------------------------------
# _combine_stopovers_with_via
# ---------------------------------------------------------------------------


def test_no_stopovers_returns_shaping_via_unchanged():
    """Without stopovers the shaping via-points pass through untouched."""
    shaping = ["48.05,8.05", "48.07,8.07"]
    result = _combine_stopovers_with_via(None, shaping, "48.0,8.0", "48.1,8.1")
    assert result == shaping


def test_stopovers_only_kept_in_user_order():
    """Stopovers with no shaping via-points are returned in the driver's order."""
    stops = ["48.06,8.06", "48.03,8.03"]
    result = _combine_stopovers_with_via(stops, None, "48.0,8.0", "48.1,8.1")
    # User order is preserved even though 48.06 projects further along the line.
    assert result == stops


def test_shaping_via_slotted_in_by_corridor_position():
    """Shaping via-points are ordered among stopovers by position along the route."""
    stops = ["48.03,8.03", "48.07,8.07"]      # early, late
    shaping = ["48.05,8.05"]                    # middle
    result = _combine_stopovers_with_via(stops, shaping, "48.0,8.0", "48.1,8.1")
    assert result == ["48.03,8.03", "48.05,8.05", "48.07,8.07"]


def test_user_stop_order_preserved_even_when_geographically_reversed():
    """A later stop that projects earlier on the line still keeps its user order."""
    # Driver asks for 48.08 first, then 48.02 — an intentional out-and-back.
    stops = ["48.08,8.08", "48.02,8.02"]
    result = _combine_stopovers_with_via(stops, None, "48.0,8.0", "48.1,8.1")
    assert result == stops


# ---------------------------------------------------------------------------
# Orchestrator.generation_pass forwards stopovers as via
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generation_pass_forwards_stopovers_as_via():
    """Stopovers reach HERE as via-points (forcing the route through them)."""
    decoded = _decoded([(48.0, 8.0), (48.05, 8.05), (48.1, 8.1)])

    mock_client = AsyncMock(spec=HereClient)
    mock_client.route = AsyncMock(return_value=[decoded])
    mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_client, scorer=RouteScorer())
        await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.1,8.1",
            weights=_BLEND_WEIGHTS,
            stopovers=["48.05,8.05"],
        )

    _, kwargs = mock_client.route.call_args
    assert kwargs["via"] == ["48.05,8.05"]
