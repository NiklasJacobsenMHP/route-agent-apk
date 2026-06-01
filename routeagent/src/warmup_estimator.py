"""
Route Shaping Agent — Warm-Up Estimator.

Estimates how long the coldest metric needs to reach its operating threshold
using a simple linear model, then walks the route's per-section durations to
locate the warm-up waypoint. The result is advisory metadata only — it never
triggers reshaping or changes candidate selection.

Gated by WARMUP_ENABLED (default False). When disabled, returns None immediately.

Requirements: R4.1, R4.2, R4.3, R4.4
Design reference: Components and Interfaces / WarmUpEstimator, Correctness Properties / Property 5
"""

from __future__ import annotations

from typing import Optional

from config import (
    ENGINE_OPERATING_THRESHOLD_C,
    TIRE_OPERATING_THRESHOLD_C,
    WARMUP_ENABLED,
    WARMUP_RATE_C_PER_S,
)
from models import Candidate, VehicleTelemetry, Waypoint


def estimate_warmup(
    telemetry: Optional[VehicleTelemetry],
    route: Candidate,
    warmup_enabled: bool = WARMUP_ENABLED,
) -> Optional[Waypoint]:
    """
    Estimate the warm-up waypoint for the coldest metric.

    When enabled, computes how many seconds the coldest below-threshold metric
    needs to reach its operating threshold (using a linear warm-up rate), then
    walks the route's per-section durations to find the geographic point reached
    after that many seconds.

    Args:
        telemetry:      Vehicle telemetry block, or None if not supplied.
        route:          The selected route candidate (provides points, actions,
                        spans, and summary for duration/distance walking).
        warmup_enabled: Whether the warm-up capability is enabled. Defaults to
                        the WARMUP_ENABLED config value (False).

    Returns:
        A Waypoint if a warm-up point was computed, or None if:
          - warmup_enabled is False (R4.3)
          - telemetry is absent
          - no metric is below threshold (vehicle already warm)
          - the warm-up duration exceeds the route duration (waypoint would be
            beyond the route end)

    Requirements: R4.1, R4.2, R4.3, R4.4
    Design reference: Components and Interfaces / WarmUpEstimator
    """
    # Gate: disabled → no computation (R4.3)
    if not warmup_enabled:
        return None

    # No telemetry → cannot estimate
    if telemetry is None:
        return None

    # Find the coldest metric (largest delta below threshold)
    deltas: list[float] = []

    engine_delta = ENGINE_OPERATING_THRESHOLD_C - telemetry.engine_temp_c
    if engine_delta > 0:
        deltas.append(engine_delta)

    tire_delta = TIRE_OPERATING_THRESHOLD_C - telemetry.tire_temp_c
    if tire_delta > 0:
        deltas.append(tire_delta)

    # No cold metrics → vehicle already warm
    if not deltas:
        return None

    # Compute warm-up seconds for the coldest metric (largest delta)
    max_delta = max(deltas)
    warmup_seconds = max_delta / WARMUP_RATE_C_PER_S

    # Walk the route to find the point reached after warmup_seconds
    return _find_waypoint_at_time(route, warmup_seconds)


def _find_waypoint_at_time(
    route: Candidate,
    target_seconds: float,
) -> Optional[Waypoint]:
    """
    Walk the route's sections to find the geographic point reached after
    a given number of seconds.

    Uses the route's actions (turn-by-turn segments with duration and length)
    to accumulate time. When the target time falls within a section, linearly
    interpolates the position within that section.

    If actions don't have duration data, falls back to uniform speed derived
    from the route summary (total_length / total_duration).

    Args:
        route:          The route candidate.
        target_seconds: The number of seconds to walk along the route.

    Returns:
        A Waypoint at the interpolated position, or None if the target time
        exceeds the route duration.
    """
    total_duration_s = route.summary.duration_s
    total_length_m = route.summary.length_m

    # If target exceeds route duration, waypoint would be beyond route end
    if target_seconds >= total_duration_s:
        return None

    # Strategy: use actions if they have duration data, otherwise use
    # uniform speed from summary
    sections = _build_sections(route)

    if sections:
        return _walk_sections(sections, route.points, target_seconds)

    # Fallback: uniform speed model
    return _uniform_speed_waypoint(route, target_seconds)


def _build_sections(
    route: Candidate,
) -> list[tuple[float, float, int]]:
    """
    Build a list of (duration_s, length_m, point_offset) tuples from route actions.

    Only includes actions that have both duration and length data.

    Returns:
        List of (duration, length, offset) tuples, or empty list if actions
        lack the required data.
    """
    sections: list[tuple[float, float, int]] = []

    for action in route.actions:
        if action.duration is not None and action.length is not None and action.duration > 0:
            offset = action.offset if action.offset is not None else 0
            sections.append((float(action.duration), float(action.length), offset))

    return sections


def _walk_sections(
    sections: list[tuple[float, float, int]],
    points: list[tuple[float, float]],
    target_seconds: float,
) -> Optional[Waypoint]:
    """
    Walk through sections accumulating time until target_seconds is reached.

    Interpolates within the section where the target falls.

    Args:
        sections:       List of (duration_s, length_m, point_offset) tuples.
        points:         Route polyline points as (lat, lng) tuples.
        target_seconds: Time to walk along the route.

    Returns:
        Waypoint at the interpolated position, or None if sections don't
        cover enough time.
    """
    accumulated_time = 0.0
    accumulated_distance = 0.0

    for duration_s, length_m, point_offset in sections:
        if accumulated_time + duration_s >= target_seconds:
            # Target falls within this section — interpolate
            remaining_time = target_seconds - accumulated_time
            fraction = remaining_time / duration_s if duration_s > 0 else 0.0
            section_distance = fraction * length_m
            total_offset_m = accumulated_distance + section_distance

            # Interpolate geographic position
            lat, lng = _interpolate_position(
                points, point_offset, fraction, len(points)
            )

            return Waypoint(
                lat=lat,
                lng=lng,
                offset_m=total_offset_m,
                eta_s=target_seconds,
            )

        accumulated_time += duration_s
        accumulated_distance += length_m

    # Sections didn't cover enough time — fall back to uniform speed
    return None


def _interpolate_position(
    points: list[tuple[float, float]],
    start_offset: int,
    fraction: float,
    total_points: int,
) -> tuple[float, float]:
    """
    Interpolate a geographic position within a section of the polyline.

    Uses the start_offset (point index) and fraction to estimate position.
    For simplicity, linearly interpolates between the start point and the
    next available point.

    Args:
        points:       All route polyline points.
        start_offset: Index of the starting point for this section.
        fraction:     How far through the section (0.0 to 1.0).
        total_points: Total number of points in the polyline.

    Returns:
        (lat, lng) tuple for the interpolated position.
    """
    if not points:
        return (0.0, 0.0)

    # Clamp start_offset to valid range
    idx = min(max(start_offset, 0), len(points) - 1)

    # Find the end point for interpolation (next point or same if at end)
    next_idx = min(idx + 1, len(points) - 1)

    start_lat, start_lng = points[idx]
    end_lat, end_lng = points[next_idx]

    # Linear interpolation
    lat = start_lat + fraction * (end_lat - start_lat)
    lng = start_lng + fraction * (end_lng - start_lng)

    return (lat, lng)


def _uniform_speed_waypoint(
    route: Candidate,
    target_seconds: float,
) -> Optional[Waypoint]:
    """
    Compute waypoint using uniform speed derived from route summary.

    Assumes constant speed = total_length / total_duration across the route.

    Args:
        route:          The route candidate.
        target_seconds: Time to walk along the route.

    Returns:
        Waypoint at the computed offset, or None if route has no points.
    """
    if not route.points or route.summary.duration_s <= 0:
        return None

    total_duration_s = float(route.summary.duration_s)
    total_length_m = float(route.summary.length_m)

    # Uniform speed
    speed_m_per_s = total_length_m / total_duration_s
    offset_m = speed_m_per_s * target_seconds

    # Fraction along the route
    fraction = target_seconds / total_duration_s

    # Interpolate position along the full polyline
    num_points = len(route.points)
    float_idx = fraction * (num_points - 1)
    idx = int(float_idx)
    sub_fraction = float_idx - idx

    idx = min(max(idx, 0), num_points - 1)
    next_idx = min(idx + 1, num_points - 1)

    start_lat, start_lng = route.points[idx]
    end_lat, end_lng = route.points[next_idx]

    lat = start_lat + sub_fraction * (end_lat - start_lat)
    lng = start_lng + sub_fraction * (end_lng - start_lng)

    return Waypoint(
        lat=lat,
        lng=lng,
        offset_m=offset_m,
        eta_s=target_seconds,
    )
