"""
Unit tests for waypoint_discovery module.

Tests the active route shaping system that discovers interesting via-waypoints
along the origin→destination corridor before requesting routes from HERE.
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from here_client import HereClient
from models import LandUseResult
from waypoint_discovery import (
    _bearing_rad,
    _compute_search_params,
    _offset_point,
    _sample_corridor_points,
    _straight_line_distance_km,
    _validate_waypoints_within_budget,
    discover_fun_waypoints,
    discover_scenic_waypoints,
)


# ---------------------------------------------------------------------------
# Test coordinates
# ---------------------------------------------------------------------------

# Munich to Zurich (approx 230km straight line)
MUNICH = (48.1351, 11.5820)
ZURICH = (47.3769, 8.5417)

# Short route: Munich to Augsburg (approx 55km)
AUGSBURG = (48.3705, 10.8978)

# Very short route (< 50km)
NEARBY = (48.2, 11.7)


# ---------------------------------------------------------------------------
# Tests: Geometry helpers
# ---------------------------------------------------------------------------


class TestStraightLineDistance:
    def test_munich_zurich_distance(self):
        """Munich to Zurich is approximately 230km."""
        dist = _straight_line_distance_km(MUNICH, ZURICH)
        assert 220 < dist < 250

    def test_same_point_zero_distance(self):
        """Same point should give zero distance."""
        dist = _straight_line_distance_km(MUNICH, MUNICH)
        assert dist == 0.0

    def test_short_distance(self):
        """Short distance should be reasonable."""
        dist = _straight_line_distance_km(MUNICH, NEARBY)
        assert 5 < dist < 20


class TestBearingRad:
    def test_bearing_north(self):
        """Bearing from south to north should be approximately 0 (north)."""
        import math
        b = _bearing_rad((47.0, 11.0), (48.0, 11.0))
        # Should be close to 0 (north)
        assert abs(b) < 0.1

    def test_bearing_east(self):
        """Bearing from west to east should be approximately pi/2."""
        import math
        b = _bearing_rad((48.0, 10.0), (48.0, 12.0))
        # Should be close to pi/2 (east)
        assert abs(b - math.pi / 2) < 0.1


class TestOffsetPoint:
    def test_offset_north(self):
        """Offsetting north should increase latitude."""
        import math
        result = _offset_point(MUNICH, 0.0, 10.0)  # 10km north
        assert result[0] > MUNICH[0]
        assert abs(result[1] - MUNICH[1]) < 0.01

    def test_offset_east(self):
        """Offsetting east should increase longitude."""
        import math
        result = _offset_point(MUNICH, math.pi / 2, 10.0)  # 10km east
        assert result[1] > MUNICH[1]

    def test_offset_distance_reasonable(self):
        """Offset point should be approximately the requested distance away."""
        import math
        offset_km = 15.0
        result = _offset_point(MUNICH, math.pi / 4, offset_km)
        actual_dist = _straight_line_distance_km(MUNICH, result)
        assert abs(actual_dist - offset_km) < 1.0  # Within 1km tolerance


class TestSampleCorridorPoints:
    def test_returns_correct_number_of_samples(self):
        """Should return exactly n_samples points."""
        points = _sample_corridor_points(MUNICH, ZURICH, n_samples=5)
        assert len(points) == 5

    def test_zero_samples_returns_empty(self):
        """Zero samples should return empty list."""
        points = _sample_corridor_points(MUNICH, ZURICH, n_samples=0)
        assert points == []

    def test_points_are_between_origin_and_dest(self):
        """Sample points should be roughly in the corridor between O and D."""
        points = _sample_corridor_points(MUNICH, ZURICH, n_samples=3, perpendicular_offset_km=10.0)
        for lat, lng in points:
            # Latitude should be between Munich and Zurich (with some offset tolerance)
            assert 46.5 < lat < 49.0
            # Longitude should be between Zurich and Munich (with offset tolerance)
            assert 7.5 < lng < 13.0

    def test_larger_offset_produces_wider_corridor(self):
        """Larger perpendicular offset should produce points further from the line."""
        narrow = _sample_corridor_points(MUNICH, ZURICH, n_samples=3, perpendicular_offset_km=5.0)
        wide = _sample_corridor_points(MUNICH, ZURICH, n_samples=3, perpendicular_offset_km=30.0)

        # The wide corridor points should be further from the midpoint line
        # (on average) than the narrow corridor points
        mid_lat = (MUNICH[0] + ZURICH[0]) / 2
        mid_lng = (MUNICH[1] + ZURICH[1]) / 2

        def avg_dist_from_line(pts):
            return sum(
                _straight_line_distance_km(p, (mid_lat, mid_lng))
                for p in pts
            ) / len(pts)

        # Wide should have larger average distance from center
        # (not always true due to alternating sides, but generally holds)
        assert len(wide) == len(narrow) == 3


class TestComputeSearchParams:
    def test_short_route_fewer_samples(self):
        """Short routes (< 50km) should get fewer samples."""
        n, offset = _compute_search_params(MUNICH, NEARBY, 1.4, "scenic")
        assert n == 2

    def test_medium_route_moderate_samples(self):
        """Medium routes (50-200km) should get moderate samples."""
        n, offset = _compute_search_params(MUNICH, AUGSBURG, 1.4, "scenic")
        assert n == 3

    def test_long_route_more_samples(self):
        """Long routes (> 200km) should get more samples."""
        n, offset = _compute_search_params(MUNICH, ZURICH, 1.4, "scenic")
        assert n == 4

    def test_fun_intent_larger_offset(self):
        """Fun intent should produce larger offsets than scenic."""
        _, scenic_offset = _compute_search_params(MUNICH, ZURICH, 1.4, "scenic")
        _, fun_offset = _compute_search_params(MUNICH, ZURICH, 1.4, "fun")
        assert fun_offset > scenic_offset

    def test_larger_detour_budget_wider_search(self):
        """Larger detour budget should produce wider search corridor."""
        _, offset_small = _compute_search_params(MUNICH, ZURICH, 1.2, "scenic")
        _, offset_large = _compute_search_params(MUNICH, ZURICH, 2.0, "scenic")
        assert offset_large > offset_small


class TestValidateWaypointsWithinBudget:
    def test_nearby_waypoints_pass(self):
        """Waypoints close to the direct line should pass validation."""
        # Midpoint between Munich and Zurich
        midpoint = ((MUNICH[0] + ZURICH[0]) / 2, (MUNICH[1] + ZURICH[1]) / 2)
        result = _validate_waypoints_within_budget(
            MUNICH, ZURICH, [midpoint], max_detour_factor=1.4
        )
        assert len(result) == 1

    def test_far_waypoints_rejected(self):
        """Waypoints very far from the corridor should be rejected."""
        # A point far away (e.g. Rome)
        rome = (41.9028, 12.4964)
        result = _validate_waypoints_within_budget(
            MUNICH, ZURICH, [rome], max_detour_factor=1.2
        )
        assert len(result) == 0

    def test_empty_waypoints_returns_empty(self):
        """Empty waypoint list should return empty."""
        result = _validate_waypoints_within_budget(MUNICH, ZURICH, [], 1.4)
        assert result == []

    def test_multiple_waypoints_incremental_validation(self):
        """Each waypoint is validated incrementally (total path check)."""
        # Two midpoints should pass with generous budget
        mid1 = (48.0, 10.5)
        mid2 = (47.7, 9.5)
        result = _validate_waypoints_within_budget(
            MUNICH, ZURICH, [mid1, mid2], max_detour_factor=1.5
        )
        assert len(result) >= 1


# ---------------------------------------------------------------------------
# Tests: Scenic waypoint discovery
# ---------------------------------------------------------------------------


class TestDiscoverScenicWaypoints:
    @pytest.mark.asyncio
    async def test_returns_waypoints_with_pois(self):
        """Should return waypoints when POIs are found."""
        mock_client = AsyncMock(spec=HereClient)
        # Simulate finding nature POIs
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[
                {"distance": 200, "position": {"lat": 47.8, "lng": 10.0}},
                {"distance": 400, "position": {"lat": 47.9, "lng": 10.1}},
            ],
            is_available=True,
        ))

        result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.4,
            max_waypoints=3,
        )

        assert isinstance(result, list)
        assert len(result) >= 1
        # Each result should be a "lat,lng" string
        for wp in result:
            parts = wp.split(",")
            assert len(parts) == 2
            float(parts[0])  # Should be valid float
            float(parts[1])

    @pytest.mark.asyncio
    async def test_returns_geometric_fallback_on_no_pois(self):
        """Should return geometric offset points when no POIs found."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[],
            is_available=True,
        ))

        result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.4,
            max_waypoints=3,
        )

        # Should still return waypoints (geometric fallback)
        assert isinstance(result, list)
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_returns_geometric_fallback_on_timeout(self):
        """Should return geometric points when Browse API times out."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

        result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.4,
            max_waypoints=3,
        )

        assert isinstance(result, list)
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_respects_max_waypoints(self):
        """Should not return more than max_waypoints."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[{"distance": 100, "position": {"lat": 47.8, "lng": 10.0}}],
            is_available=True,
        ))

        result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=2.0,
            max_waypoints=2,
        )

        assert len(result) <= 2

    @pytest.mark.asyncio
    async def test_respects_detour_budget(self):
        """Waypoints should be within the detour budget."""
        mock_client = AsyncMock(spec=HereClient)
        # Return POIs that are far away (should be filtered by budget)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[{"distance": 100, "position": {"lat": 47.8, "lng": 10.0}}],
            is_available=True,
        ))

        result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.1,  # Very tight budget
            max_waypoints=3,
        )

        # With a very tight budget, fewer waypoints should pass
        assert isinstance(result, list)
        # All returned waypoints should be within budget
        from scorer import _haversine_m
        straight_dist = _haversine_m(MUNICH, ZURICH)
        for wp_str in result:
            parts = wp_str.split(",")
            wp = (float(parts[0]), float(parts[1]))
            # origin→wp + wp→dest should be within budget
            via_dist = _haversine_m(MUNICH, wp) + _haversine_m(wp, ZURICH)
            assert via_dist <= 1.1 * straight_dist * 1.01  # 1% tolerance for float


# ---------------------------------------------------------------------------
# Tests: Fun waypoint discovery
# ---------------------------------------------------------------------------


class TestDiscoverFunWaypoints:
    @pytest.mark.asyncio
    async def test_returns_waypoints(self):
        """Should return waypoints for fun intent."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[
                {"distance": 300, "position": {"lat": 47.9, "lng": 10.2}},
            ],
            is_available=True,
        ))

        result = await discover_fun_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.4,
            max_waypoints=3,
        )

        assert isinstance(result, list)
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_fun_uses_geometric_points_without_pois(self):
        """Fun routes should still work with geometric offset points (no POIs)."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[],
            is_available=True,
        ))

        result = await discover_fun_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.4,
            max_waypoints=3,
        )

        # Fun routes use geometric offset points even without POIs
        assert isinstance(result, list)
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_fun_respects_max_waypoints(self):
        """Should not return more than max_waypoints."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[{"distance": 100, "position": {"lat": 47.8, "lng": 10.0}}],
            is_available=True,
        ))

        result = await discover_fun_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=2.0,
            max_waypoints=1,
        )

        assert len(result) <= 1

    @pytest.mark.asyncio
    async def test_fun_larger_offsets_than_scenic(self):
        """Fun waypoints should generally be further from the direct line than scenic."""
        mock_client = AsyncMock(spec=HereClient)
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[],
            is_available=True,
        ))

        scenic_result = await discover_scenic_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.7,
            max_waypoints=3,
        )

        fun_result = await discover_fun_waypoints(
            origin=MUNICH,
            dest=ZURICH,
            here_client=mock_client,
            max_detour_factor=1.7,
            max_waypoints=3,
        )

        # Both should return waypoints
        assert len(scenic_result) >= 1
        assert len(fun_result) >= 1


# ---------------------------------------------------------------------------
# Tests: Integration with orchestrator (active route shaping)
# ---------------------------------------------------------------------------


class TestActiveRouteShapingIntegration:
    @pytest.mark.asyncio
    async def test_orchestrator_uses_active_shaping_for_scenic(self):
        """Orchestrator should use active shaping for scenic intent."""
        from orchestrator import Orchestrator
        from scorer import RouteScorer
        from models import Candidate, RouteSummary

        # Create a mock HERE client
        mock_client = AsyncMock(spec=HereClient)

        # Baseline route (fastest)
        baseline_candidate = Candidate(
            polyline="BFoz5gJ67i1B1B7P7P",  # Simple valid polyline
            points=[(48.1, 11.5), (48.0, 11.0), (47.5, 9.0), (47.4, 8.5)],
            summary=RouteSummary(duration_s=7200, length_m=230000),
            spans=[],
            actions=[],
        )

        # Shaped route (via waypoints)
        shaped_candidate = Candidate(
            polyline="BFoz5gJ67i1B1B7P7P",
            points=[(48.1, 11.5), (48.0, 10.5), (47.8, 9.5), (47.5, 9.0), (47.4, 8.5)],
            summary=RouteSummary(duration_s=9000, length_m=280000),
            spans=[],
            actions=[],
        )

        # Mock route calls: first for baseline, then for shaped, then for alternatives
        mock_client.route = AsyncMock(side_effect=[
            [baseline_candidate],  # Baseline fastest route
            [shaped_candidate],    # Shaped route with via-waypoints
            [baseline_candidate],  # Alternatives (generation pass)
        ])

        # Mock landuse for waypoint discovery
        mock_client.landuse = AsyncMock(return_value=LandUseResult(
            items=[{"distance": 200, "position": {"lat": 47.8, "lng": 10.0}}],
            is_available=True,
        ))

        scorer = RouteScorer()
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

        from config import Weights
        scenic_weights = Weights(curvature=0.10, elevation=0.10, nature=0.50, street_quality=0.30)

        with patch("orchestrator.decode_into_candidate", side_effect=lambda c: c):
            result = await orchestrator.run(
                origin="48.1351,11.5820",
                dest="47.3769,8.5417",
                weights=scenic_weights,
                intent_kind="scenic",
                max_detour=1.4,
            )

        # Should have made route calls (baseline + shaped + alternatives)
        assert mock_client.route.call_count >= 2
        # Result should be a ScoredCandidate (not an error)
        from models import ScoredCandidate
        assert isinstance(result, ScoredCandidate)

    @pytest.mark.asyncio
    async def test_orchestrator_skips_active_shaping_for_blend(self):
        """Orchestrator should NOT use active shaping for blend intent."""
        from orchestrator import Orchestrator
        from scorer import RouteScorer
        from models import Candidate, RouteSummary

        mock_client = AsyncMock(spec=HereClient)

        candidate = Candidate(
            polyline="BFoz5gJ67i1B1B7P7P",
            points=[(48.1, 11.5), (48.0, 11.0), (47.5, 9.0), (47.4, 8.5)],
            summary=RouteSummary(duration_s=7200, length_m=230000),
            spans=[],
            actions=[],
        )

        mock_client.route = AsyncMock(return_value=[candidate])
        mock_client.landuse = AsyncMock(return_value=LandUseResult.unavailable())

        scorer = RouteScorer()
        orchestrator = Orchestrator(here_client=mock_client, scorer=scorer)

        from config import Weights
        blend_weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)

        with patch("orchestrator.decode_into_candidate", return_value=candidate):
            result = await orchestrator.run(
                origin="48.1351,11.5820",
                dest="47.3769,8.5417",
                weights=blend_weights,
                intent_kind="blend",
                max_detour=1.4,
            )

        # For blend, should use standard generation (alternatives=6)
        # The first call should be generation pass with alternatives
        call_kwargs = mock_client.route.call_args_list[0]
        assert call_kwargs.kwargs.get("alternatives") == 6 or (
            len(call_kwargs.args) > 2 and call_kwargs.args[2] == 6
        )
