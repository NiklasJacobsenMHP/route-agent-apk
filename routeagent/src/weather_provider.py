"""
Route Shaping Agent — Weather Provider.

Wraps a weather data source as an AgentCore Gateway MCP tool (`weather_along`),
keyed from AgentCore Identity (R5.3). Samples the selected polyline at
`WEATHER_SAMPLE_SPACING_M` intervals, classifies each sample against configured
risk categories, and emits a `weather` advisory with `affected_segment` when
any sampled point reports a condition in a risk category.

Timeout-bounded by `WEATHER_TIMEOUT_S`; on timeout/error returns
`weather_checked=false` with no advisory (R1.4).

The credential for the weather API comes exclusively from AgentCore Identity —
never in source/config/logs/traces (R5.3).

Requirements: R1.1, R1.2, R1.4, R5.3
Design reference: Components and Interfaces / WeatherProvider
"""

from __future__ import annotations

import asyncio
import math
from typing import Any, Awaitable, Callable, Protocol

from config import WEATHER_RISK_CATEGORIES, WEATHER_SAMPLE_SPACING_M, WEATHER_TIMEOUT_S
from models import Advisory, Segment


# ---------------------------------------------------------------------------
# Type alias for the injectable weather data source
# ---------------------------------------------------------------------------

# The callable receives a (lat, lng) tuple and returns a dict with weather
# conditions at that point. The dict should contain a "conditions" key with
# a list of condition category strings (e.g. "precipitation", "snow_ice").
# Signature: async ((lat, lng)) -> {"conditions": ["precipitation", ...]}
WeatherSourceCallable = Callable[
    [tuple[float, float]], Awaitable[dict[str, Any]]
]


# ---------------------------------------------------------------------------
# Earth radius for haversine calculations
# ---------------------------------------------------------------------------

_EARTH_RADIUS_M = 6_371_000.0


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def _haversine_m(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Return the great-circle distance in metres between two (lat, lng) points."""
    lat1, lng1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lng2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _sample_polyline(
    polyline: list[tuple[float, float]],
    spacing_m: float,
) -> list[tuple[int, float]]:
    """
    Sample indices along a polyline at approximately `spacing_m` intervals.

    Returns a list of (point_index, cumulative_distance_m) tuples representing
    the sampled points. Always includes the first point (index 0, distance 0).

    Args:
        polyline: List of (lat, lng) tuples forming the route polyline.
        spacing_m: Desired spacing between samples in metres.

    Returns:
        List of (index, cumulative_distance_m) for each sampled point.
    """
    if not polyline:
        return []

    samples: list[tuple[int, float]] = [(0, 0.0)]
    cumulative = 0.0
    last_sample_dist = 0.0

    for i in range(1, len(polyline)):
        segment_dist = _haversine_m(polyline[i - 1], polyline[i])
        cumulative += segment_dist

        if cumulative - last_sample_dist >= spacing_m:
            samples.append((i, cumulative))
            last_sample_dist = cumulative

    return samples


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def weather_along(
    polyline: list[tuple[float, float]],
    route_length_m: float,
    weather_source: WeatherSourceCallable,
    *,
    spacing_m: int = WEATHER_SAMPLE_SPACING_M,
    timeout_s: int = WEATHER_TIMEOUT_S,
    risk_categories: frozenset[str] = WEATHER_RISK_CATEGORIES,
) -> tuple[list[Advisory], bool]:
    """
    Check weather conditions along a route polyline.

    Samples the polyline at `spacing_m` intervals, queries the weather data
    source at each sample point, and classifies results against the configured
    risk categories. If any sampled point reports a condition in a risk
    category, emits a `weather` advisory with severity "warning" and an
    `affected_segment` (start_offset_m, end_offset_m).

    The weather API credential is resolved exclusively from AgentCore Identity
    at call time — it never appears in source, config, logs, or traces (R5.3).

    Args:
        polyline: List of (lat, lng) tuples forming the route geometry.
        route_length_m: Total route length in metres (from RouteSummary).
        weather_source: Async callable that accepts a (lat, lng) tuple and
            returns a dict with a "conditions" key listing active weather
            condition categories at that point.
        spacing_m: Distance between sample points in metres.
        timeout_s: Maximum time allowed for the entire weather check.
        risk_categories: Set of condition category strings that trigger an
            advisory.

    Returns:
        A tuple of (advisories, weather_checked):
          - advisories: list containing zero or one Advisory of type "weather"
          - weather_checked: True if the check completed successfully,
                             False if it timed out or errored

    Requirements: R1.1, R1.2, R1.4, R5.3
    Design reference: Components and Interfaces / WeatherProvider
    """
    try:
        advisories = await asyncio.wait_for(
            _check_weather(
                polyline, route_length_m, weather_source, spacing_m, risk_categories
            ),
            timeout=timeout_s,
        )
        return (advisories, True)
    except Exception:
        # Fail-safe: on any exception (timeout, network, parse error, etc.)
        # return weather_checked=false without raising (R1.4, R5.2).
        return ([], False)


async def _check_weather(
    polyline: list[tuple[float, float]],
    route_length_m: float,
    weather_source: WeatherSourceCallable,
    spacing_m: int,
    risk_categories: frozenset[str],
) -> list[Advisory]:
    """
    Internal implementation: sample, query, classify, and build advisories.

    Separated from the timeout wrapper so that the timeout applies to the
    entire operation including all network calls.
    """
    if not polyline:
        return []

    samples = _sample_polyline(polyline, spacing_m)
    if not samples:
        return []

    # Track affected segments: (start_offset_m, end_offset_m, categories)
    affected_start: float | None = None
    affected_end: float | None = None
    triggered_categories: set[str] = set()

    for idx, offset_m in samples:
        point = polyline[idx]
        result = await weather_source(point)

        conditions = result.get("conditions", [])
        matched = risk_categories.intersection(conditions)

        if matched:
            triggered_categories.update(matched)
            if affected_start is None:
                affected_start = offset_m
            affected_end = offset_m

    if not triggered_categories:
        return []

    # Build the advisory with affected_segment
    # Use the route_length_m as the upper bound for end_offset_m
    segment = Segment(
        start_offset_m=affected_start if affected_start is not None else 0.0,
        end_offset_m=min(
            affected_end + spacing_m if affected_end is not None else route_length_m,
            route_length_m,
        ),
    )

    categories_str = ", ".join(sorted(triggered_categories))
    message = (
        f"Weather risk along route: {categories_str}. "
        f"Affected segment: {segment.start_offset_m:.0f}m – {segment.end_offset_m:.0f}m."
    )

    advisory = Advisory(
        type="weather",
        severity="warning",
        message=message,
        affected_segment=segment,
    )

    return [advisory]
