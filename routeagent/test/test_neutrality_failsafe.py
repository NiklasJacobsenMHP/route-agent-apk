"""
Neutrality and fail-safe tests for the advisory pipeline.

Validates:
  - Advisory neutrality (R1.5, R2.5): the selected candidate and its scores are
    identical whether or not advisory checks run; advisories are read-only observers.
  - Fail-safe (R1.4, R2.3, R5.2): any check failure yields `checked=false` and a valid
    route response; no advisory failure propagates as a routing error.

**Validates: Requirements 1.4, 1.5, 2.3, 2.5, 5.2**

Design reference: Correctness Properties / Properties 1, 2
"""

import asyncio
import copy
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from advisory_stage import AdvisoryStage
from config import Weights
from models import (
    Action,
    Advisory,
    AdvisoryResult,
    Candidate,
    Intent,
    RouteSummary,
    ScoredCandidate,
    VehicleTelemetry,
)
from response_builder import ResponseBuilder


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

# A polyline long enough for weather sampling (~5km)
LONG_POLYLINE: list[tuple[float, float]] = [
    (48.0 + i * 0.0009, 11.0) for i in range(51)
]

SAMPLE_ENCODED_POLYLINE = "BFoz5xJ67i1B1B7PzIhaxL7Y"


def _fun_intent() -> Intent:
    """Create a fun-oriented intent."""
    return Intent(
        kind="fun",
        weights=Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15),
        assumed_default=False,
    )


def _cold_telemetry() -> VehicleTelemetry:
    """Telemetry with both engine and tire below threshold."""
    return VehicleTelemetry(engine_temp_c=42.0, tire_temp_c=18.0, ambient_temp_c=5.0)


def _make_candidate() -> Candidate:
    """Create a realistic Candidate for testing."""
    return Candidate(
        polyline=SAMPLE_ENCODED_POLYLINE,
        points=LONG_POLYLINE,
        summary=RouteSummary(duration_s=600, length_m=5000),
        spans=[],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north", offset=0),
            Action(action="turn", duration=10, length=2500, instruction="Turn left onto B12", offset=5),
            Action(action="arrive", duration=0, length=2500, instruction="Arrive", offset=10),
        ],
    )


def _make_scored_candidate() -> ScoredCandidate:
    """Create a ScoredCandidate with fixed scores."""
    return ScoredCandidate(
        candidate=_make_candidate(),
        scores={
            "curvature": 0.82,
            "elevation": 0.65,
            "nature": 0.50,
            "street_quality": 0.70,
            "total": 0.72,
        },
        degraded=[],
    )


def _build_full_response(scored: ScoredCandidate, intent: Intent, advisory_result: AdvisoryResult) -> dict:
    """Build a complete response with advisory merged in."""
    builder = ResponseBuilder()
    response = builder.build(
        scored=scored,
        intent=intent,
        iterations=1,
        origin="48.0,11.0",
        dest="48.045,11.0",
    )
    return builder.merge_advisory(response, advisory_result)


def _hit_weather_source():
    """Weather source that always returns precipitation."""
    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": ["precipitation"]}
    return _source


def _clear_weather_source():
    """Weather source that returns no risk conditions."""
    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": []}
    return _source


def _timeout_weather_source():
    """Weather source that sleeps beyond any reasonable timeout."""
    async def _source(point: tuple[float, float]) -> dict:
        await asyncio.sleep(60.0)
        return {"conditions": []}
    return _source


def _error_weather_source():
    """Weather source that raises RuntimeError."""
    async def _source(point: tuple[float, float]) -> dict:
        raise RuntimeError("Weather API unavailable")
    return _source


def _is_valid_route_response(response: dict) -> bool:
    """Check that a response is a valid route response (not an error)."""
    if response.get("partial_response_blocked", False):
        return False
    if "route" not in response:
        return False
    route = response["route"]
    if "polyline" not in route or "summary" not in route:
        return False
    if route["summary"].get("distance_m") is None:
        return False
    if route["summary"].get("duration_s") is None:
        return False
    return True


# ---------------------------------------------------------------------------
# Tests — Neutrality: candidate and scores identical with checks on vs. off
# ---------------------------------------------------------------------------


class TestNeutralityScoresUnchanged:
    """
    Advisory neutrality (R1.5, R2.5): the selected candidate and its scores are
    identical whether or not advisory checks run.
    """

    @pytest.mark.asyncio
    async def test_candidate_identical_with_advisory_on_vs_off(self):
        """
        Run the full advisory pipeline with a fun-oriented route and cold
        telemetry + weather hit. Compare the candidate's polyline, points,
        summary, and scores to a baseline run without advisory. They must be
        byte-identical.
        """
        scored = _make_scored_candidate()
        intent = _fun_intent()
        builder = ResponseBuilder()

        # --- Baseline: build response WITHOUT advisory ---
        response_baseline = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,11.0",
            dest="48.045,11.0",
        )

        # --- With advisory: run AdvisoryStage, then merge ---
        stage = AdvisoryStage(weather_source=_hit_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        response_with_advisory = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,11.0",
            dest="48.045,11.0",
        )
        response_with_advisory = builder.merge_advisory(response_with_advisory, advisory_result)

        # --- Assert byte-identical route, scores, instructions ---
        assert response_baseline["route"]["polyline"] == response_with_advisory["route"]["polyline"]
        assert response_baseline["route"]["summary"] == response_with_advisory["route"]["summary"]
        assert response_baseline["route"]["waypoints"] == response_with_advisory["route"]["waypoints"]
        assert response_baseline["shaping"]["scores"] == response_with_advisory["shaping"]["scores"]
        assert response_baseline["instructions"] == response_with_advisory["instructions"]
        assert response_baseline["shaping"]["intent"] == response_with_advisory["shaping"]["intent"]
        assert response_baseline["shaping"]["weights"] == response_with_advisory["shaping"]["weights"]
        assert response_baseline["shaping"]["iterations"] == response_with_advisory["shaping"]["iterations"]
        assert response_baseline["shaping"]["degraded"] == response_with_advisory["shaping"]["degraded"]

    @pytest.mark.asyncio
    async def test_candidate_unchanged_when_advisory_raises(self):
        """
        Run with advisory stage raising an exception. Verify candidate and
        scores are unchanged compared to baseline.
        """
        scored = _make_scored_candidate()
        intent = _fun_intent()
        builder = ResponseBuilder()

        # Snapshot scores and candidate before
        scores_before = copy.deepcopy(scored.scores)
        polyline_before = scored.candidate.polyline
        summary_before = copy.deepcopy(scored.candidate.summary)

        # Simulate advisory stage raising
        class ExplodingAdvisoryStage(AdvisoryStage):
            async def run(self, route, intent, telemetry):
                raise RuntimeError("Advisory stage exploded")

        failing_stage = ExplodingAdvisoryStage(weather_source=None)

        advisory_result = AdvisoryResult()
        try:
            advisory_result = await failing_stage.run(
                route=scored.candidate,
                intent=intent,
                telemetry=_cold_telemetry(),
            )
        except Exception:
            pass  # fail-safe pattern

        # Build response
        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,11.0",
            dest="48.045,11.0",
        )
        response = builder.merge_advisory(response, advisory_result)

        # Candidate and scores unchanged
        assert scored.scores == scores_before
        assert scored.candidate.polyline == polyline_before
        assert scored.candidate.summary.length_m == summary_before.length_m
        assert scored.candidate.summary.duration_s == summary_before.duration_s

        # Response is still valid
        assert _is_valid_route_response(response)

    @pytest.mark.asyncio
    async def test_candidate_unchanged_when_weather_times_out(self):
        """
        Run with weather timeout. Verify candidate and scores are unchanged.
        """
        scored = _make_scored_candidate()
        intent = _fun_intent()
        builder = ResponseBuilder()

        # Snapshot
        scores_before = copy.deepcopy(scored.scores)
        polyline_before = scored.candidate.polyline

        # Run advisory with timeout source
        stage = AdvisoryStage(weather_source=_timeout_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        # Build response
        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,11.0",
            dest="48.045,11.0",
        )
        response = builder.merge_advisory(response, advisory_result)

        # Candidate and scores unchanged
        assert scored.scores == scores_before
        assert scored.candidate.polyline == polyline_before

        # Response is valid
        assert _is_valid_route_response(response)
        # Weather timed out, so weather_checked is False
        assert response["weather_checked"] is False
        # Thermal still ran
        assert response["thermal_checked"] is True


# ---------------------------------------------------------------------------
# Tests — Fail-safe: every check-failure path yields a valid route
# ---------------------------------------------------------------------------


class TestFailSafeWeatherError:
    """
    Weather source raises RuntimeError → response has weather_checked=False,
    route is valid.
    """

    @pytest.mark.asyncio
    async def test_weather_runtime_error_yields_valid_route(self):
        """Weather RuntimeError → weather_checked=False, valid route returned."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_error_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert response["weather_checked"] is False
        assert _is_valid_route_response(response)
        assert response["route"]["polyline"] == SAMPLE_ENCODED_POLYLINE


class TestFailSafeWeatherTimeout:
    """
    Weather source times out → response has weather_checked=False, route is valid.
    """

    @pytest.mark.asyncio
    async def test_weather_timeout_yields_valid_route(self):
        """Weather timeout → weather_checked=False, valid route returned."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_timeout_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert response["weather_checked"] is False
        assert _is_valid_route_response(response)
        assert response["route"]["polyline"] == SAMPLE_ENCODED_POLYLINE


class TestFailSafeTelemetryAbsent:
    """
    Telemetry absent → response has thermal_checked=False, route is valid.
    """

    @pytest.mark.asyncio
    async def test_absent_telemetry_yields_valid_route(self):
        """No telemetry → thermal_checked=False, valid route returned."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_clear_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=None,
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert response["thermal_checked"] is False
        assert _is_valid_route_response(response)
        assert response["route"]["polyline"] == SAMPLE_ENCODED_POLYLINE


class TestFailSafeAdvisoryStageRaises:
    """
    AdvisoryStage itself raises → response has both flags False, route is valid.
    """

    @pytest.mark.asyncio
    async def test_advisory_stage_exception_yields_valid_route(self):
        """AdvisoryStage raises → both flags False, valid route returned."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        class ExplodingStage(AdvisoryStage):
            async def run(self, route, intent, telemetry):
                raise RuntimeError("Entire advisory stage crashed")

        stage = ExplodingStage(weather_source=None)

        # Simulate fail-safe wiring pattern
        advisory_result = AdvisoryResult()
        try:
            advisory_result = await stage.run(
                route=scored.candidate,
                intent=intent,
                telemetry=_cold_telemetry(),
            )
        except Exception:
            pass  # fail-safe: default AdvisoryResult

        response = _build_full_response(scored, intent, advisory_result)

        assert response["weather_checked"] is False
        assert response["thermal_checked"] is False
        assert _is_valid_route_response(response)
        assert response["route"]["polyline"] == SAMPLE_ENCODED_POLYLINE


class TestFailSafeResponseStructure:
    """
    All failure paths produce a response with `advisories` (list),
    `weather_checked`, `thermal_checked` present.
    """

    @pytest.mark.asyncio
    async def test_weather_error_has_all_advisory_fields(self):
        """Weather error → advisories, weather_checked, thermal_checked all present."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_error_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert "advisories" in response
        assert isinstance(response["advisories"], list)
        assert "weather_checked" in response
        assert "thermal_checked" in response

    @pytest.mark.asyncio
    async def test_timeout_has_all_advisory_fields(self):
        """Weather timeout → advisories, weather_checked, thermal_checked all present."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_timeout_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=_cold_telemetry(),
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert "advisories" in response
        assert isinstance(response["advisories"], list)
        assert "weather_checked" in response
        assert "thermal_checked" in response

    @pytest.mark.asyncio
    async def test_absent_telemetry_has_all_advisory_fields(self):
        """Absent telemetry → advisories, weather_checked, thermal_checked all present."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        stage = AdvisoryStage(weather_source=_clear_weather_source())
        advisory_result = await stage.run(
            route=scored.candidate,
            intent=intent,
            telemetry=None,
        )

        response = _build_full_response(scored, intent, advisory_result)

        assert "advisories" in response
        assert isinstance(response["advisories"], list)
        assert "weather_checked" in response
        assert "thermal_checked" in response

    @pytest.mark.asyncio
    async def test_advisory_stage_crash_has_all_advisory_fields(self):
        """AdvisoryStage crash → advisories, weather_checked, thermal_checked all present."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        class CrashingStage(AdvisoryStage):
            async def run(self, route, intent, telemetry):
                raise ValueError("Unexpected internal error")

        stage = CrashingStage(weather_source=None)

        advisory_result = AdvisoryResult()
        try:
            advisory_result = await stage.run(
                route=scored.candidate,
                intent=intent,
                telemetry=_cold_telemetry(),
            )
        except Exception:
            pass

        response = _build_full_response(scored, intent, advisory_result)

        assert "advisories" in response
        assert isinstance(response["advisories"], list)
        assert "weather_checked" in response
        assert "thermal_checked" in response

    @pytest.mark.asyncio
    async def test_all_failure_paths_produce_empty_advisories_list(self):
        """All failure paths produce an advisories list (possibly with thermal advisory)."""
        scored = _make_scored_candidate()
        intent = _fun_intent()

        # Case 1: Weather error (thermal still runs with cold telemetry)
        stage1 = AdvisoryStage(weather_source=_error_weather_source())
        result1 = await stage1.run(
            route=scored.candidate, intent=intent, telemetry=_cold_telemetry()
        )
        resp1 = _build_full_response(scored, intent, result1)
        assert isinstance(resp1["advisories"], list)

        # Case 2: No telemetry (weather still runs)
        stage2 = AdvisoryStage(weather_source=_clear_weather_source())
        result2 = await stage2.run(
            route=scored.candidate, intent=intent, telemetry=None
        )
        resp2 = _build_full_response(scored, intent, result2)
        assert isinstance(resp2["advisories"], list)

        # Case 3: Full stage crash
        advisory_result_crash = AdvisoryResult()
        resp3 = _build_full_response(scored, intent, advisory_result_crash)
        assert isinstance(resp3["advisories"], list)
        assert resp3["advisories"] == []
