"""
Unit tests for routeagent.src.weather_provider

Validates:
  - Hit: weather source returns a risk category match → weather advisory with affected_segment
  - Miss: weather source returns no risk conditions → no advisory, weather_checked=True
  - Timeout: weather source raises TimeoutError → weather_checked=false, no advisory
  - Error: weather source raises generic exception → weather_checked=false, no advisory

Requirements: R1.1, R1.2, R1.4, R5.3
Design reference: Components and Interfaces / WeatherProvider
"""

import asyncio
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from weather_provider import weather_along, _sample_polyline


# ---------------------------------------------------------------------------
# Test fixtures — polyline and helpers
# ---------------------------------------------------------------------------

# A simple polyline of ~2km (roughly 0.018 degrees latitude ≈ 2km)
# Points spaced ~200m apart along a north-south line
SIMPLE_POLYLINE: list[tuple[float, float]] = [
    (48.0 + i * 0.0018, 11.0) for i in range(11)
]
# Total route length approximately 2000m
SIMPLE_ROUTE_LENGTH_M = 2000.0


# A longer polyline (~5km) for testing multiple samples at 500m spacing
LONG_POLYLINE: list[tuple[float, float]] = [
    (48.0 + i * 0.0009, 11.0) for i in range(51)
]
LONG_ROUTE_LENGTH_M = 5000.0


# ---------------------------------------------------------------------------
# Mock weather sources
# ---------------------------------------------------------------------------


def make_hit_source(conditions: list[str]):
    """Create a weather source that always returns the given conditions."""

    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": conditions}

    return _source


def make_miss_source():
    """Create a weather source that returns no risk conditions."""

    async def _source(point: tuple[float, float]) -> dict:
        return {"conditions": []}

    return _source


def make_timeout_source(delay_s: float = 10.0):
    """Create a weather source that sleeps longer than the timeout."""

    async def _source(point: tuple[float, float]) -> dict:
        await asyncio.sleep(delay_s)
        return {"conditions": []}

    return _source


def make_error_source(error: Exception = RuntimeError("API unavailable")):
    """Create a weather source that raises an exception."""

    async def _source(point: tuple[float, float]) -> dict:
        raise error

    return _source


def make_partial_hit_source(hit_indices: set[int]):
    """Create a weather source that returns conditions only at specific sample indices."""
    call_count = {"n": 0}

    async def _source(point: tuple[float, float]) -> dict:
        idx = call_count["n"]
        call_count["n"] += 1
        if idx in hit_indices:
            return {"conditions": ["precipitation"]}
        return {"conditions": []}

    return _source


# ---------------------------------------------------------------------------
# Tests — Hit (risk category match)
# ---------------------------------------------------------------------------


class TestWeatherProviderHit:
    """Weather source returns a risk category match → advisory with affected_segment."""

    @pytest.mark.asyncio
    async def test_precipitation_hit(self):
        """Precipitation at all sample points → weather advisory."""
        source = make_hit_source(["precipitation"])
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 1
        adv = advisories[0]
        assert adv.type == "weather"
        assert adv.severity == "warning"
        assert "precipitation" in adv.message
        assert adv.affected_segment is not None
        assert adv.affected_segment.start_offset_m >= 0
        assert adv.affected_segment.end_offset_m <= LONG_ROUTE_LENGTH_M

    @pytest.mark.asyncio
    async def test_snow_ice_hit(self):
        """Snow/ice at all sample points → weather advisory."""
        source = make_hit_source(["snow_ice"])
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 1
        assert advisories[0].type == "weather"
        assert "snow_ice" in advisories[0].message

    @pytest.mark.asyncio
    async def test_multiple_risk_categories(self):
        """Multiple risk categories → single advisory mentioning all."""
        source = make_hit_source(["precipitation", "high_wind"])
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 1
        assert "precipitation" in advisories[0].message
        assert "high_wind" in advisories[0].message

    @pytest.mark.asyncio
    async def test_affected_segment_bounds(self):
        """Affected segment has valid start < end and within route length."""
        source = make_hit_source(["reduced_visibility"])
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        seg = advisories[0].affected_segment
        assert seg is not None
        assert seg.start_offset_m < seg.end_offset_m
        assert seg.start_offset_m >= 0
        assert seg.end_offset_m <= LONG_ROUTE_LENGTH_M

    @pytest.mark.asyncio
    async def test_non_risk_conditions_ignored(self):
        """Conditions not in risk categories are ignored."""
        source = make_hit_source(["clear_sky", "partly_cloudy"])
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 0


# ---------------------------------------------------------------------------
# Tests — Miss (no risk conditions)
# ---------------------------------------------------------------------------


class TestWeatherProviderMiss:
    """Weather source returns no risk conditions → no advisory, weather_checked=True."""

    @pytest.mark.asyncio
    async def test_no_conditions(self):
        """Empty conditions list → no advisory, check succeeded."""
        source = make_miss_source()
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 0

    @pytest.mark.asyncio
    async def test_empty_polyline(self):
        """Empty polyline → no advisory, check succeeded (nothing to sample)."""
        source = make_miss_source()
        advisories, weather_checked = await weather_along(
            [], 0.0, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is True
        assert len(advisories) == 0


# ---------------------------------------------------------------------------
# Tests — Timeout
# ---------------------------------------------------------------------------


class TestWeatherProviderTimeout:
    """Weather source times out → weather_checked=false, no advisory, no exception."""

    @pytest.mark.asyncio
    async def test_timeout_returns_false(self):
        """Source sleeps beyond timeout → ([], False) without raising."""
        source = make_timeout_source(delay_s=10.0)
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=0.1
        )

        assert weather_checked is False
        assert len(advisories) == 0

    @pytest.mark.asyncio
    async def test_timeout_does_not_raise(self):
        """Timeout is handled internally — no exception propagates."""
        source = make_timeout_source(delay_s=10.0)
        # This should not raise
        result = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=0.1
        )
        assert result == ([], False)


# ---------------------------------------------------------------------------
# Tests — Error
# ---------------------------------------------------------------------------


class TestWeatherProviderError:
    """Weather source raises exception → weather_checked=false, no advisory."""

    @pytest.mark.asyncio
    async def test_runtime_error(self):
        """RuntimeError from source → ([], False)."""
        source = make_error_source(RuntimeError("Connection refused"))
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is False
        assert len(advisories) == 0

    @pytest.mark.asyncio
    async def test_value_error(self):
        """ValueError from source → ([], False)."""
        source = make_error_source(ValueError("Bad response"))
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is False
        assert len(advisories) == 0

    @pytest.mark.asyncio
    async def test_os_error(self):
        """OSError from source → ([], False)."""
        source = make_error_source(OSError("Network unreachable"))
        advisories, weather_checked = await weather_along(
            LONG_POLYLINE, LONG_ROUTE_LENGTH_M, source, spacing_m=500, timeout_s=5
        )

        assert weather_checked is False
        assert len(advisories) == 0


# ---------------------------------------------------------------------------
# Tests — Polyline sampling helper
# ---------------------------------------------------------------------------


class TestSamplePolyline:
    """Unit tests for the _sample_polyline helper."""

    def test_empty_polyline(self):
        """Empty polyline → empty samples."""
        assert _sample_polyline([], 500) == []

    def test_single_point(self):
        """Single point → one sample at index 0."""
        samples = _sample_polyline([(48.0, 11.0)], 500)
        assert len(samples) == 1
        assert samples[0] == (0, 0.0)

    def test_spacing_respected(self):
        """Samples are spaced at approximately the requested interval."""
        samples = _sample_polyline(LONG_POLYLINE, 500)
        # With a ~5km polyline and 500m spacing, expect ~10 samples
        assert len(samples) >= 5
        # First sample is always at index 0
        assert samples[0] == (0, 0.0)
        # Distances between consecutive samples should be >= spacing
        for i in range(1, len(samples)):
            gap = samples[i][1] - samples[i - 1][1]
            assert gap >= 400  # Allow some tolerance for discrete point spacing
