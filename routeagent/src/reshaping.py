"""
Route Shaping Agent — reshaping helpers.

Implements segment-based area ranking and via-point selection for the
iterative reshaping loop.

Requirements: R4.1
Design reference: Data Models / Reshaping loop
"""

from __future__ import annotations

import math

from config import DETOUR_BUDGET, Weights
from models import Candidate, ScoredCandidate
from scorer import (
    _haversine_m,
    bearing,
    bearing_delta,
    compute_curvature,
    compute_street_quality,
)


# ---------------------------------------------------------------------------
# Segment scoring
# ---------------------------------------------------------------------------


def _split_into_segments(
    points: list[tuple[float, float]],
    n_segments: int,
) -> list[list[tuple[float, float]]]:
    """Split a polyline into *n_segments* roughly equal-length segments.

    Each segment is a sub-list of consecutive points. The split is done by
    distributing points as evenly as possible across segments (by index count).
    When there are fewer points than segments, some segments may be empty.

    Args:
        points:     Ordered (lat, lng) tuples from the decoded polyline.
        n_segments: Desired number of segments (>= 1).

    Returns:
        A list of *n_segments* sub-lists. Each sub-list contains at least 0
        points. Adjacent segments share their boundary point (the last point
        of segment i is duplicated as the first point of segment i+1) to
        allow per-segment length/curvature computation.
    """
    if n_segments <= 0:
        return []
    if not points:
        return [[] for _ in range(n_segments)]

    # Compute cumulative arc-length along the polyline
    cum_lengths = [0.0]
    for i in range(1, len(points)):
        cum_lengths.append(cum_lengths[-1] + _haversine_m(points[i - 1], points[i]))

    total_length = cum_lengths[-1]
    if total_length == 0.0:
        # All points are identical — put them all in the first segment
        segments: list[list[tuple[float, float]]] = [list(points)]
        segments.extend([] for _ in range(n_segments - 1))
        return segments

    segment_length = total_length / n_segments
    segments = []
    seg_start_idx = 0

    for seg_i in range(n_segments):
        target_end = segment_length * (seg_i + 1)
        # Find the first point index whose cumulative length >= target_end
        seg_end_idx = seg_start_idx
        for j in range(seg_start_idx, len(points)):
            seg_end_idx = j
            if cum_lengths[j] >= target_end:
                break

        # Include the boundary point in both segments
        seg_points = points[seg_start_idx : seg_end_idx + 1]
        segments.append(seg_points)
        seg_start_idx = seg_end_idx  # next segment starts at boundary

    return segments


def _score_segment(
    points: list[tuple[float, float]],
    weights: Weights,
) -> float:
    """Compute a simplified weighted score for a single segment.

    Uses curvature and street-quality (from geometry alone) as proxies.
    Elevation and nature are not available at segment granularity without
    additional API calls, so they contribute 0.5 (neutral) each.

    The returned score is in [0, 1] — lower means more room for improvement.
    """
    if len(points) < 2:
        return 0.5  # neutral for degenerate segments

    # Approximate segment length from haversine
    seg_length_m = sum(
        _haversine_m(points[i], points[i + 1]) for i in range(len(points) - 1)
    )

    curvature = compute_curvature(points, seg_length_m) if seg_length_m > 0 else 0.0
    # No span data at segment level — assume neutral street quality
    street_quality = 0.5
    elevation = 0.5
    nature = 0.5

    score = (
        weights.curvature * curvature
        + weights.elevation * elevation
        + weights.nature * nature
        + weights.street_quality * street_quality
    )
    return score


def _segment_midpoint(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Return the geographic midpoint of a segment (average of all points)."""
    if not points:
        return (0.0, 0.0)
    lat = sum(p[0] for p in points) / len(points)
    lng = sum(p[1] for p in points) / len(points)
    return (lat, lng)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def rank_areas_by_segment_score(
    scored_candidates: list[ScoredCandidate],
    weights: Weights,
    n_segments: int = 10,
) -> list[dict]:
    """Divide the best candidate's route into segments and rank by score.

    This is a "best available" selector (R4.1): it returns ALL segments ranked
    by score (ascending — lowest-scoring first, meaning best improvement
    targets), regardless of whether any segment exceeds a threshold.

    Args:
        scored_candidates: List of scored candidates from the current pass.
                           The best candidate (highest total score) is used.
        weights:           Weight vector for per-segment scoring.
        n_segments:        Number of segments to divide the route into.

    Returns:
        A list of dicts sorted by score ascending (worst segments first):
        ``[{"segment_idx": int, "score": float, "midpoint": (lat, lng)}, ...]``
        Returns an empty list if no candidates or no usable geometry.
    """
    if not scored_candidates:
        return []

    # Use the best candidate's route geometry
    best = max(scored_candidates, key=lambda sc: sc.scores["total"])
    points = best.candidate.points

    if len(points) < 2:
        return []

    segments = _split_into_segments(points, n_segments)

    ranked: list[dict] = []
    for idx, seg_points in enumerate(segments):
        if len(seg_points) < 2:
            continue
        score = _score_segment(seg_points, weights)
        midpoint = _segment_midpoint(seg_points)
        ranked.append({
            "segment_idx": idx,
            "score": score,
            "midpoint": midpoint,
        })

    # Sort ascending by score — lowest-scoring segments are the best
    # candidates for improvement (they have the most room to improve)
    ranked.sort(key=lambda x: x["score"])
    return ranked


def choose_via_points(
    ranked_areas: list[dict],
    origin: str,
    dest: str,
    fastest_length_m: float,
    detour_budget: float = DETOUR_BUDGET,
    max_via: int = 3,
) -> list[str]:
    """Select top 1–3 via points from ranked areas within the detour budget.

    For each target area, the midpoint is used as the via coordinate. A simple
    distance check validates that routing through the via point doesn't exceed
    the detour budget (origin→via + via→dest <= budget * fastest_length_m).

    Args:
        ranked_areas:     Ranked segment dicts from rank_areas_by_segment_score().
        origin:           Origin as "lat,lng" string.
        dest:             Destination as "lat,lng" string.
        fastest_length_m: Length of the fastest route in metres.
        detour_budget:    Maximum allowed route distance as a multiplier of
                          fastest_length_m (default: DETOUR_BUDGET = 1.40).
        max_via:          Maximum number of via points to return (1–3).

    Returns:
        A list of "lat,lng" strings suitable for the HERE API `via` parameter.
        Returns an empty list if ranked_areas is empty.
    """
    if not ranked_areas:
        return []

    if fastest_length_m <= 0:
        return []

    # Parse origin and destination coordinates
    origin_parts = origin.split(",")
    dest_parts = dest.split(",")
    origin_coord = (float(origin_parts[0]), float(origin_parts[1]))
    dest_coord = (float(dest_parts[0]), float(dest_parts[1]))

    max_distance_m = detour_budget * fastest_length_m

    # Select the worst-scoring areas (ranked_areas is sorted by score ascending)
    # that fit the detour budget, keeping each one's position along the route.
    chosen: list[dict] = []

    for area in ranked_areas:
        if len(chosen) >= max_via:
            break

        midpoint = area["midpoint"]

        # Simple distance check: origin→via + via→dest must be within budget
        dist_via = (
            _haversine_m(origin_coord, midpoint)
            + _haversine_m(midpoint, dest_coord)
        )

        if dist_via <= max_distance_m:
            chosen.append(area)

    # Order the chosen vias by their position along the route (segment_idx), not
    # by score. HERE routes through vias in the given order, so an unordered list
    # makes the route double back on itself (origin → late via → earlier via → …).
    chosen.sort(key=lambda a: a.get("segment_idx", 0))

    return [f"{a['midpoint'][0]},{a['midpoint'][1]}" for a in chosen]
