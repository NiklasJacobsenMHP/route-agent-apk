"""
Unit tests for routeagent.src.advisory_stage

Validates:
  - Non-fun-oriented intent → empty advisories, both flags False (skipped)
  - Fun-oriented with telemetry below threshold and weather hit → both advisories present, both flags True
  - Fun-oriented with no telemetry → thermal_checked=False, weather advisory still runs
  - Fun-oriented with weather timeout → weather_checked=False, thermal advisory still present
  - Fun-oriented with both checks passing (no issues) → empty advisories, both flags True

Requirements: R1.3, R2.4, R3.1, R3.3
Design reference: Components and Interfaces / AdvisoryStage
"""

import asyncio
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from advisory_stage import AdvisoryStage
from config import Weights
from models import (
    AdvisoryResult,
    Candidate,
    Intent,
    RouteSummary,
    VehicleTelemetry,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

# A simple polyline (~2km north-south line)
SIMPLE_POLYLINE: list[tuple[float, float]] = [
    (48.0 + i * 0.0018, 11.0) for i in range(11)
]

# A longer polyline (~5km) for weather sampling
LONG_POLYLINE: list[tuple[float, float]] = [
    (48.0 + i * 0.0009, 11.0) for i in range(51)
]


def _make_candidate(polyline: list[tuple[float, float]] | None = None) -> Candidate:
    """Create a minimal Candidate for testing."""
    pts = polyline if polyline is not None else LONG_POLYLINE
    return Candidate(
        polyline="encoded_placeholder",
        points=pts,
        summary=RouteSummary(duration_s=600, length_m=5000),
        spans=[],
        actions=[],
    )


def _fun_intent() -> Intent:
    """Create a fun-oriented intent."""
    return Intent(
        kind="fun",
        weights=Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15),
        assumed_default=False,
    )


def _scenic_intent() -> Intent:
    """Create a non-fun-oriented (scenic) intent."""
    return Intent(
        kind="scenic",
        weights=Weights(curvature=0.10, elevation=0.10, nature=0.50, street_quality=0.30),
        assumed_default=False,
    )


def _blend_not_fun_intent() -> Intent:
    """Create a blend intent that is NOT fun-oriented (curvature+elevation <= 0.5)."""
    return Intent(
        kind="blend",
        weights=Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25),
        assumed_default=False,
    )


def _cold_telemetry() -> VehicleTelemetry:
    """Telemetry with both engine and tire below threshold."""
    return VehicleTelemetry(engine_temp_c=42.0, tire_temp_c=18.0)


def _warm_telemetry() -> VehicleTelemetry:
    """Telemetry with both engine and tire above threshold."""
    return VehicleTelemetry(engine_temp_c=95.0, tire_temp_c=45.0)


# ---------------------------------------------------------------------------
# Mock weather sources
# ---------------------------------------------------------------------------


def _make_hit_weather_source():
    """Weather source that always returns precipitation."""

    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": ["precipitation"]}

    return _source


def _make_clear_weather_source():
    """Weather source that returns no risk conditions."""

    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": []}

    return _source


def _make_timeout_weather_source():
    """Weather source that sleeps beyond any reasonable timeout."""

    async def _source(point: tuple[float, float]) -> dict:
        await asyncio.sleep(60.0)
        return {"conditions": []}

    return _source


# ---------------------------------------------------------------------------
# Tests — Non-fun-oriented intent (gating)
# ---------------------------------------------------------------------------


class TestAdvisoryStageGating:
    """Non-fun-oriented intent → empty advisories, both flags False (skipped)."""

    @pytest.mark.asyncio
    async def test_scenic_intent_skips_checks(self):
        """Scenic intent → empty advisories, both flags False."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_scenic_intent(),
            telemetry=_cold_telemetry(),
        )

        assert result.advisories == []
        assert result.weather_checked is False
        assert result.thermal_checked is False

    @pytest.mark.asyncio
    async def test_blend_not_fun_skips_checks(self):
        """Blend intent with curvature+elevation <= 0.5 → skipped."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_blend_not_fun_intent(),
            telemetry=_cold_telemetry(),
        )

        assert result.advisories == []
        assert result.weather_checked is False
        assert result.thermal_checked is False

    @pytest.mark.asyncio
    async def test_comfort_intent_skips_checks(self):
        """Comfort intent → skipped."""
        comfort_intent = Intent(
            kind="comfort",
            weights=Weights(curvature=0.05, elevation=0.05, nature=0.10, street_quality=0.80),
            assumed_default=False,
        )
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=comfort_intent,
            telemetry=_cold_telemetry(),
        )

        assert result.advisories == []
        assert result.weather_checked is False
        assert result.thermal_checked is False


# ---------------------------------------------------------------------------
# Tests — Fun-oriented with both checks producing advisories
# ---------------------------------------------------------------------------


class TestAdvisoryStageFullRun:
    """Fun-oriented with telemetry below threshold and weather hit → both advisories."""

    @pytest.mark.asyncio
    async def test_both_advisories_present(self):
        """Cold telemetry + weather hit → cold + weather advisories, both flags True."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_cold_telemetry(),
        )

        assert result.thermal_checked is True
        assert result.weather_checked is True
        assert len(result.advisories) >= 2

        types = [a.type for a in result.advisories]
        assert "cold" in types
        assert "weather" in types

    @pytest.mark.asyncio
    async def test_advisory_result_type(self):
        """Result is an AdvisoryResult dataclass."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_cold_telemetry(),
        )

        assert isinstance(result, AdvisoryResult)


# ---------------------------------------------------------------------------
# Tests — Fun-oriented with no telemetry
# ---------------------------------------------------------------------------


class TestAdvisoryStageNoTelemetry:
    """Fun-oriented with no telemetry → thermal_checked=False, weather still runs."""

    @pytest.mark.asyncio
    async def test_no_telemetry_thermal_skipped(self):
        """No telemetry → thermal_checked=False, no cold advisory."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=None,
        )

        assert result.thermal_checked is False
        assert result.weather_checked is True

        # Only weather advisory, no cold advisory
        types = [a.type for a in result.advisories]
        assert "cold" not in types
        assert "weather" in types

    @pytest.mark.asyncio
    async def test_no_telemetry_weather_still_runs(self):
        """Weather check runs independently of telemetry presence."""
        stage = AdvisoryStage(weather_source=_make_hit_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=None,
        )

        assert result.weather_checked is True
        assert len(result.advisories) >= 1


# ---------------------------------------------------------------------------
# Tests — Fun-oriented with weather timeout
# ---------------------------------------------------------------------------


class TestAdvisoryStageWeatherTimeout:
    """Fun-oriented with weather timeout → weather_checked=False, thermal still present."""

    @pytest.mark.asyncio
    async def test_weather_timeout_thermal_still_runs(self):
        """Weather times out → weather_checked=False, thermal advisory still present."""
        stage = AdvisoryStage(weather_source=_make_timeout_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_cold_telemetry(),
        )

        assert result.weather_checked is False
        assert result.thermal_checked is True

        # Cold advisory present, no weather advisory
        types = [a.type for a in result.advisories]
        assert "cold" in types
        assert "weather" not in types

    @pytest.mark.asyncio
    async def test_weather_timeout_does_not_block_result(self):
        """Weather timeout doesn't prevent returning a valid AdvisoryResult."""
        stage = AdvisoryStage(weather_source=_make_timeout_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_warm_telemetry(),
        )

        assert isinstance(result, AdvisoryResult)
        assert result.weather_checked is False
        assert result.thermal_checked is True


# ---------------------------------------------------------------------------
# Tests — Fun-oriented with both checks passing (no issues)
# ---------------------------------------------------------------------------


class TestAdvisoryStageNoIssues:
    """Fun-oriented with both checks passing → empty advisories, both flags True."""

    @pytest.mark.asyncio
    async def test_warm_vehicle_clear_weather(self):
        """Warm telemetry + clear weather → no advisories, both flags True."""
        stage = AdvisoryStage(weather_source=_make_clear_weather_source())
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_warm_telemetry(),
        )

        assert result.advisories == []
        assert result.weather_checked is True
        assert result.thermal_checked is True

    @pytest.mark.asyncio
    async def test_no_weather_source_configured(self):
        """No weather source → weather_checked=False, thermal still runs."""
        stage = AdvisoryStage(weather_source=None)
        result = await stage.run(
            route=_make_candidate(),
            intent=_fun_intent(),
            telemetry=_warm_telemetry(),
        )

        assert result.weather_checked is False
        assert result.thermal_checked is True
        assert result.advisories == []
