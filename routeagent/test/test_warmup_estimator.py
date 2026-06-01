"""
Unit tests for routeagent.src.warmup_estimator

Validates:
  - WARMUP_ENABLED=True with cold telemetry → waypoint at expected offset
  - WARMUP_ENABLED=True with warm telemetry → no waypoint
  - WARMUP_ENABLED=False → no waypoint regardless of telemetry
  - Waypoint never triggers reshaping or changes selection (advisory metadata only)
  - Waypoint offset is within route bounds

Requirements: R4.1, R4.2, R4.3, R4.4
Design reference: Components and Interfaces / WarmUpEstimator, Correctness Properties / Property 5
"""

import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import (
    ENGINE_OPERATING_THRESHOLD_C,
    TIRE_OPERATING_THRESHOLD_C,
    WARMUP_RATE_C_PER_S,
)
from models import (
    Action,
    Candidate,
    RouteSummary,
    Span,
    VehicleTelemetry,
    Waypoint,
)
from warmup_estimator import estimate_warmup


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


def _make_route_with_actions() -> Candidate:
    """
    Create a route with well-defined actions for deterministic waypoint testing.

    Route: 10 km total, 600 seconds total duration.
    Actions:
      - Section 1: 200s, 3000m, starts at point index 0
      - Section 2: 200s, 4000m, starts at point index 3
      - Section 3: 200s, 3000m, starts at point index 6

    Points: 10 evenly spaced points along a north-south line.
    """
    points = [(48.0 + i * 0.009, 11.0) for i in range(10)]
    return Candidate(
        polyline="encoded_placeholder",
        points=points,
        summary=RouteSummary(duration_s=600, length_m=10000),
        spans=[],
        actions=[
            Action(action="depart", duration=200, length=3000, instruction="Head north", offset=0),
            Action(action="continue", duration=200, length=4000, instruction="Continue", offset=3),
            Action(action="arrive", duration=200, length=3000, instruction="Arrive", offset=6),
        ],
    )


def _make_route_no_action_durations() -> Candidate:
    """
    Create a route with actions that lack duration data (fallback to uniform speed).
    """
    points = [(48.0 + i * 0.009, 11.0) for i in range(10)]
    return Candidate(
        polyline="encoded_placeholder",
        points=points,
        summary=RouteSummary(duration_s=600, length_m=10000),
        spans=[],
        actions=[
            Action(action="depart", duration=None, length=None, instruction="Head north", offset=0),
            Action(action="arrive", duration=None, length=None, instruction="Arrive", offset=9),
        ],
    )


def _cold_telemetry() -> VehicleTelemetry:
    """Telemetry with tire at 18°C (threshold 30°C) → delta=12°C, warmup=120s."""
    return VehicleTelemetry(engine_temp_c=95.0, tire_temp_c=18.0)


def _very_cold_telemetry() -> VehicleTelemetry:
    """
    Telemetry with engine at 42°C (threshold 80°C) → delta=38°C, warmup=380s.
    Tire at 18°C (threshold 30°C) → delta=12°C, warmup=120s.
    Coldest metric is engine (largest delta).
    """
    return VehicleTelemetry(engine_temp_c=42.0, tire_temp_c=18.0)


def _warm_telemetry() -> VehicleTelemetry:
    """Telemetry with both metrics above threshold."""
    return VehicleTelemetry(engine_temp_c=95.0, tire_temp_c=45.0)


# ---------------------------------------------------------------------------
# Tests — WARMUP_ENABLED=False (R4.3)
# ---------------------------------------------------------------------------


class TestWarmupDisabled:
    """With WARMUP_ENABLED=False, no waypoint is computed regardless of telemetry."""

    def test_disabled_with_cold_telemetry(self):
        """Disabled flag → None even with cold telemetry."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=False,
        )
        assert result is None

    def test_disabled_with_very_cold_telemetry(self):
        """Disabled flag → None even with very cold telemetry."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_very_cold_telemetry(),
            route=route,
            warmup_enabled=False,
        )
        assert result is None

    def test_disabled_with_warm_telemetry(self):
        """Disabled flag → None with warm telemetry."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_warm_telemetry(),
            route=route,
            warmup_enabled=False,
        )
        assert result is None

    def test_disabled_with_no_telemetry(self):
        """Disabled flag → None with no telemetry."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=None,
            route=route,
            warmup_enabled=False,
        )
        assert result is None


# ---------------------------------------------------------------------------
# Tests — WARMUP_ENABLED=True, warm telemetry (no cold metrics)
# ---------------------------------------------------------------------------


class TestWarmupWarmVehicle:
    """With warm telemetry (no cold metrics), no waypoint is produced."""

    def test_warm_telemetry_no_waypoint(self):
        """All metrics above threshold → None."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_warm_telemetry(),
            route=route,
            warmup_enabled=True,
        )
        assert result is None

    def test_no_telemetry_no_waypoint(self):
        """No telemetry supplied → None."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=None,
            route=route,
            warmup_enabled=True,
        )
        assert result is None


# ---------------------------------------------------------------------------
# Tests — WARMUP_ENABLED=True, cold telemetry → waypoint at expected offset
# ---------------------------------------------------------------------------


class TestWarmupWaypointOffset:
    """
    With cold telemetry and WARMUP_ENABLED=True, verify waypoint offset
    against a fixed model calculation.

    Fixed model:
      - tire_temp_c=18, threshold=30 → delta=12°C
      - engine_temp_c=95, threshold=80 → delta=0 (above threshold)
      - Coldest metric delta = 12°C
      - warmup_seconds = 12 / 0.1 = 120s
      - Route: 3 sections of 200s each, 3000m/4000m/3000m
      - 120s falls within section 1 (0-200s)
      - fraction = 120/200 = 0.6
      - offset_m = 0 + 0.6 * 3000 = 1800m
    """

    def test_tire_cold_waypoint_offset(self):
        """Tire cold (delta=12°C) → waypoint at 1800m offset."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert isinstance(result, Waypoint)

        # Expected: warmup_seconds = 12 / 0.1 = 120s
        # Section 1: 200s, 3000m. 120s into section 1 → fraction=0.6
        # offset_m = 0.6 * 3000 = 1800m
        assert result.eta_s == 120.0
        assert result.offset_m == pytest.approx(1800.0)

    def test_very_cold_waypoint_offset(self):
        """
        Engine cold (delta=38°C) is the coldest metric.
        warmup_seconds = 38 / 0.1 = 380s
        Section 1: 200s, 3000m → accumulated: 200s, 3000m
        Section 2: 200s, 4000m → 380s falls at 180s into section 2
        fraction = 180/200 = 0.9
        offset_m = 3000 + 0.9 * 4000 = 6600m
        """
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_very_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert isinstance(result, Waypoint)

        # Expected: warmup_seconds = 38 / 0.1 = 380s
        # Section 1: 200s → accumulated 200s, 3000m
        # Section 2: 200s → 380-200=180s into section 2, fraction=0.9
        # offset_m = 3000 + 0.9 * 4000 = 6600m
        assert result.eta_s == 380.0
        assert result.offset_m == pytest.approx(6600.0)

    def test_waypoint_offset_within_route_bounds(self):
        """Waypoint offset is always within [0, route_length_m]."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert 0 <= result.offset_m <= route.summary.length_m

    def test_waypoint_eta_within_route_duration(self):
        """Waypoint eta_s is always within [0, route_duration_s]."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert 0 <= result.eta_s <= route.summary.duration_s

    def test_waypoint_has_valid_coordinates(self):
        """Waypoint lat/lng are valid geographic coordinates."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert -90 <= result.lat <= 90
        assert -180 <= result.lng <= 180


# ---------------------------------------------------------------------------
# Tests — Uniform speed fallback (no action durations)
# ---------------------------------------------------------------------------


class TestWarmupUniformSpeedFallback:
    """When actions lack duration data, falls back to uniform speed model."""

    def test_uniform_speed_waypoint(self):
        """
        No action durations → uniform speed.
        tire delta=12°C → warmup=120s
        Route: 600s total, 10000m total → speed=16.67 m/s
        offset_m = 16.67 * 120 = 2000m
        """
        route = _make_route_no_action_durations()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert result.eta_s == 120.0
        assert result.offset_m == pytest.approx(2000.0)

    def test_uniform_speed_within_bounds(self):
        """Uniform speed waypoint is within route bounds."""
        route = _make_route_no_action_durations()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert 0 <= result.offset_m <= route.summary.length_m


# ---------------------------------------------------------------------------
# Tests — Warmup exceeds route duration
# ---------------------------------------------------------------------------


class TestWarmupExceedsRoute:
    """When warm-up time exceeds route duration, no waypoint is produced."""

    def test_warmup_exceeds_route_duration(self):
        """
        If warmup_seconds >= route duration, return None.
        Engine at 20°C, threshold 80°C → delta=60°C → warmup=600s
        Route duration is 600s → warmup >= duration → None
        """
        route = _make_route_with_actions()
        telemetry = VehicleTelemetry(engine_temp_c=20.0, tire_temp_c=45.0)
        result = estimate_warmup(
            telemetry=telemetry,
            route=route,
            warmup_enabled=True,
        )

        assert result is None


# ---------------------------------------------------------------------------
# Tests — Advisory neutrality (R4.4)
# ---------------------------------------------------------------------------


class TestWarmupNeutrality:
    """Warm-up waypoint is advisory metadata only; never changes selection."""

    def test_waypoint_does_not_modify_route(self):
        """Calling estimate_warmup does not modify the route candidate."""
        route = _make_route_with_actions()
        original_polyline = route.polyline
        original_points = list(route.points)
        original_length = route.summary.length_m
        original_duration = route.summary.duration_s

        _ = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        # Route is unchanged
        assert route.polyline == original_polyline
        assert route.points == original_points
        assert route.summary.length_m == original_length
        assert route.summary.duration_s == original_duration

    def test_waypoint_is_pure_metadata(self):
        """The waypoint is a standalone Waypoint dataclass, not linked to route."""
        route = _make_route_with_actions()
        result = estimate_warmup(
            telemetry=_cold_telemetry(),
            route=route,
            warmup_enabled=True,
        )

        assert result is not None
        assert isinstance(result, Waypoint)
        # Modifying the waypoint doesn't affect the route
        result.offset_m = 99999.0
        assert route.summary.length_m == 10000
