"""
Route Shaping Agent — deterministic route scoring metrics.

All functions in this module are pure and deterministic: given the same inputs
they always produce the same output.  The language model is never invoked here.

Requirements: R3.1, R3.3, R6.1, R6.2
Design reference: Data Models / Scoring model
"""

from __future__ import annotations

import math

from config import CURV_REF, ELEV_REF, Weights
from models import Candidate, LandUseResult, ScoredCandidate, Span


# ---------------------------------------------------------------------------
# Bearing helpers (used by curvature metric)
# ---------------------------------------------------------------------------

def bearing(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Compute the initial compass bearing from p1 to p2.

    Args:
        p1: (lat, lng) in degrees.
        p2: (lat, lng) in degrees.

    Returns:
        Bearing in degrees [0, 360).
    """
    lat1 = math.radians(p1[0])
    lat2 = math.radians(p2[0])
    dlng = math.radians(p2[1] - p1[1])

    x = math.sin(dlng) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlng)

    initial_bearing = math.atan2(x, y)
    return (math.degrees(initial_bearing) + 360.0) % 360.0


def bearing_delta(b1: float, b2: float) -> float:
    """Compute the absolute angular difference between two bearings.

    Handles wrap-around correctly (e.g. 350° → 10° = 20°, not 340°).

    Args:
        b1: First bearing in degrees.
        b2: Second bearing in degrees.

    Returns:
        Absolute angular difference in [0, 180].
    """
    diff = abs(b2 - b1) % 360.0
    if diff > 180.0:
        diff = 360.0 - diff
    return diff


# ---------------------------------------------------------------------------
# Curvature metric (R3.1, R6.1)
# ---------------------------------------------------------------------------

def compute_curvature(points: list[tuple[float, float]], length_m: float) -> float:
    """Compute the normalized curvature metric for a route.

    Algorithm:
    1. For each consecutive triple (A, B, C), compute bearing A→B and B→C.
    2. Sum the absolute bearing deltas across all triples → total_deg.
    3. Divide by route length in km → deg_per_km.
    4. Normalize: min(deg_per_km / CURV_REF, 1.0).

    Args:
        points:   Ordered list of (lat, lng) tuples from the decoded polyline.
        length_m: Total route length in metres.

    Returns:
        Score in [0, 1]. 0 = perfectly straight, 1 = extremely curvy.
    """
    if len(points) < 3 or length_m <= 0.0:
        return 0.0

    total_deg = 0.0
    for i in range(len(points) - 2):
        b1 = bearing(points[i], points[i + 1])
        b2 = bearing(points[i + 1], points[i + 2])
        total_deg += bearing_delta(b1, b2)

    length_km = length_m / 1000.0
    deg_per_km = total_deg / length_km

    return min(deg_per_km / CURV_REF, 1.0)


# ---------------------------------------------------------------------------
# Elevation metric (R3.1, R3.3, R6.1)
# ---------------------------------------------------------------------------

def compute_elevation(
    elevation_data: list[float] | None,
    length_m: float,
) -> tuple[float, list[str]]:
    """
    Compute the normalized elevation metric for a route.

    The metric captures cumulative gain + loss per km, normalized to [0, 1]
    against ``ELEV_REF`` (8.0 m/km by default).

    Algorithm
    ---------
    1. Sum the absolute differences between consecutive elevation samples to
       obtain ``total_elevation_m`` (cumulative gain + loss in metres).
    2. Divide by route length in km → ``m_per_km``.
    3. Normalize: ``min(m_per_km / ELEV_REF, 1.0)``.

    Fallback
    --------
    When ``elevation_data`` is ``None`` (source unavailable), return ``0.5``
    and include ``"elevation"`` in the degraded list (R3.3).

    Parameters
    ----------
    elevation_data:
        Elevation values in metres, one per decoded polyline point, in order.
        Pass ``None`` when the elevation source is unavailable.
    length_m:
        Total route length in metres (from the HERE route summary).

    Returns
    -------
    (score, degraded_axes)
        ``score`` is in [0, 1].
        ``degraded_axes`` is ``["elevation"]`` when the source was unavailable,
        otherwise ``[]``.
    """
    # Unavailable source → neutral fallback (R3.3)
    if elevation_data is None:
        return 0.5, ["elevation"]

    # Zero-length route or fewer than 2 samples → no elevation change possible
    if length_m <= 0.0 or len(elevation_data) < 2:
        return 0.0, []

    # Sum absolute deltas between consecutive elevation samples
    total_elevation_m = sum(
        abs(elevation_data[i] - elevation_data[i - 1])
        for i in range(1, len(elevation_data))
    )

    length_km = length_m / 1000.0
    m_per_km = total_elevation_m / length_km

    score = min(m_per_km / ELEV_REF, 1.0)
    return score, []


# ---------------------------------------------------------------------------
# Haversine distance helper
# ---------------------------------------------------------------------------

_EARTH_RADIUS_M: float = 6_371_000.0  # metres


def _haversine_m(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Return the great-circle distance in metres between two (lat, lng) points."""
    lat1, lng1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lng2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# Nature-proximity metric helpers
# ---------------------------------------------------------------------------

def sample_points_along_route(
    points: list[tuple[float, float]],
    spacing_m: float,
) -> list[tuple[float, float]]:
    """Return evenly-spaced sample points along a route polyline.

    Walks the polyline segment by segment, emitting a sample point every
    *spacing_m* metres of cumulative arc length.  The first point of the
    polyline is always included.  The last point is NOT automatically appended
    (it will be included only if it happens to fall on a spacing boundary).

    Algorithm:
    1. Start at the first polyline point; emit it as the first sample.
    2. Walk each segment.  For each segment, consume as many *spacing_m*
       intervals as fit within the remaining segment length, interpolating
       the sample position linearly between the segment endpoints.
    3. Carry any leftover distance into the next segment.

    Args:
        points:    Ordered list of ``(lat, lng)`` tuples decoded from the HERE
                   Flexible Polyline.  Must contain at least 1 point.
        spacing_m: Desired spacing between consecutive sample points in metres.
                   Must be > 0.

    Returns:
        List of ``(lat, lng)`` sample points.  Always contains at least one
        point (the start of the route) when *points* is non-empty.  Returns
        an empty list when *points* is empty.

    Requirements: R3.1, R3.4
    """
    if not points or spacing_m <= 0:
        return []

    samples: list[tuple[float, float]] = [points[0]]

    if len(points) < 2:
        return samples

    # Distance accumulated since the last emitted sample
    leftover_m: float = 0.0

    for i in range(len(points) - 1):
        seg_start = points[i]
        seg_end = points[i + 1]
        seg_len = _haversine_m(seg_start, seg_end)

        if seg_len == 0:
            continue

        # How far into this segment before we emit the next sample?
        dist_to_next = spacing_m - leftover_m

        while dist_to_next <= seg_len:
            # Interpolate linearly along the segment
            frac = dist_to_next / seg_len
            lat = seg_start[0] + frac * (seg_end[0] - seg_start[0])
            lng = seg_start[1] + frac * (seg_end[1] - seg_start[1])
            samples.append((lat, lng))
            dist_to_next += spacing_m

        # Leftover distance into the next segment
        leftover_m = seg_len - (dist_to_next - spacing_m)

    return samples


# ---------------------------------------------------------------------------
# Nature-proximity metric
# ---------------------------------------------------------------------------

#: Search radius used by HereClient.landuse() — must match the call site.
_NATURE_SEARCH_RADIUS_M: float = 2000.0


def _score_sample(result: "LandUseResult") -> float | None:  # noqa: F821
    """Score a single sample point from its LandUseResult.

    Returns:
        ``None``  — if the result is unavailable (caller handles neutral fallback).
        ``0.0``   — if available but no POIs found.
        ``(0, 1]``— proximity score based on the nearest POI distance.
    """
    if not result.is_available:
        return None

    if not result.items:
        return 0.0

    min_distance_m = min(
        item.get("distance", _NATURE_SEARCH_RADIUS_M)
        for item in result.items
    )
    return max(0.0, 1.0 - min_distance_m / _NATURE_SEARCH_RADIUS_M)


def compute_nature_proximity(
    sample_results: "list[LandUseResult]",  # noqa: F821
    length_m: float,  # noqa: ARG001  (reserved for future normalization)
) -> tuple[float, list[str]]:
    """Compute the nature-proximity metric from pre-fetched land-use results.

    Takes one :class:`~models.LandUseResult` per sample point (as returned by
    :meth:`~here_client.HereClient.landuse`) and returns a ``(score, degraded)``
    pair.

    Scoring algorithm (Design reference: Data Models / Scoring model — Nature
    proximity):

    1. For each sample, compute a per-sample score:
       - ``is_available=False`` → sample is skipped (contributes to the
         "all unavailable" check but not to the mean).
       - ``is_available=True``, no items → 0.0.
       - ``is_available=True``, items present →
         ``max(0, 1 - min_distance_m / 500)``.
    2. Route metric = mean of all *available* sample scores.
    3. If ALL samples were unavailable (or *sample_results* is empty):
       return ``(0.5, ["nature"])``.

    Args:
        sample_results: List of :class:`~models.LandUseResult` objects, one per
                        sample point along the route.  May be empty.
        length_m:       Total route length in metres (reserved for future
                        per-km normalization; not used in the current formula).

    Returns:
        A ``(score, degraded_axes)`` tuple where *score* is in [0.0, 1.0] and
        *degraded_axes* is either ``[]`` or ``["nature"]``.

    Requirements: R3.1, R3.4
    """
    available_scores: list[float] = []

    for result in sample_results:
        score = _score_sample(result)
        if score is not None:
            available_scores.append(score)

    # All samples unavailable (or no samples at all) → neutral fallback (R3.4)
    if not available_scores:
        return 0.5, ["nature"]

    mean_score = sum(available_scores) / len(available_scores)
    return mean_score, []


# ---------------------------------------------------------------------------
# Speed-limit metric
# ---------------------------------------------------------------------------


def compute_speed_score(spans: list[Span], total_length_m: float) -> float:
    """Compute a normalized speed score from span speed limits.

    Computes the weighted average speed limit across all spans (weighted by
    span length) and normalizes it: 120 km/h = perfect score of 1.0.

    Args:
        spans:          List of Span objects from the HERE route response.
        total_length_m: Total route length in metres.

    Returns:
        Score in [0, 1]. Higher average speed = higher score.
        Returns 0.5 if no speed limit data is available.
    """
    if not spans or total_length_m <= 0.0:
        return 0.5

    weighted_speed = 0.0
    total_weighted_length = 0.0

    for span in spans:
        if span.speed_limit is not None and span.length is not None and span.length > 0:
            weighted_speed += span.speed_limit * span.length
            total_weighted_length += span.length

    if total_weighted_length == 0.0:
        return 0.5

    avg_speed = weighted_speed / total_weighted_length
    return min(avg_speed / 120.0, 1.0)


# ---------------------------------------------------------------------------
# Street-quality metric (R3.1)
# ---------------------------------------------------------------------------

#: Street attributes that are penalized (reduce street quality score).
_PENALIZED_ATTRIBUTES: set[str] = {"controlledAccess", "motorway", "tunnel"}


def compute_street_quality(
    spans: list[Span],
    total_length_m: float,
    intent_kind: str | None = None,
) -> float:
    """Compute the street-quality metric from span street attributes and speed limits.

    For scenic intents: penalizes motorway/tunnel fraction and rewards lower
    speed limits (quieter roads).
    For fun intents: rewards higher speed limits (fast, exciting roads).
    For blend/default: penalizes motorway/tunnel fraction and incorporates
    speed as a moderate factor.

    Algorithm:
        base_score = 1 - (penalized_length / total_length_m)
        speed_score = compute_speed_score(spans, total_length_m)

        scenic: street_quality = base_score * 0.7 + (1 - speed_score) * 0.3
        fun:    street_quality = speed_score
        blend:  street_quality = base_score * 0.5 + speed_score * 0.5

    Args:
        spans:          List of Span objects from the HERE route response.
        total_length_m: Total route length in metres.
        intent_kind:    The classified intent ("scenic", "fun", "blend", or None).

    Returns:
        Score in [0, 1]. Higher = better street quality for the given intent.
        Returns 1.0 for empty spans or zero/negative total length.
    """
    if not spans or total_length_m <= 0.0:
        return 1.0

    penalized_length = 0.0
    for span in spans:
        span_length = span.length if span.length is not None else 0
        if span_length <= 0:
            continue
        # Check if any of the span's street attributes are penalized
        if _PENALIZED_ATTRIBUTES.intersection(span.street_attributes):
            penalized_length += span_length

    if total_length_m <= 0.0:
        return 1.0

    fraction = penalized_length / total_length_m
    # Clamp to [0, 1] in case penalized_length > total_length_m (malformed data)
    base_score = max(0.0, min(1.0, 1.0 - fraction))

    speed_score = compute_speed_score(spans, total_length_m)

    if intent_kind == "fun":
        # Fun routes: higher speed = better, motorways are fine
        return speed_score
    elif intent_kind == "scenic":
        # Scenic routes: penalize motorways, reward quieter (slower) roads
        return base_score * 0.7 + (1.0 - speed_score) * 0.3
    elif intent_kind == "comfort":
        # Comfort routes: reward motorways (smooth, straight) and high speed
        # Invert the base_score — motorways are GOOD for comfort
        motorway_bonus = 1.0 - base_score  # Higher when more motorway
        return motorway_bonus * 0.4 + speed_score * 0.6
    else:
        # Blend/default: use base score, boosted/penalized by speed data
        # When no speed data is available (speed_score == 0.5), this equals base_score
        if speed_score == 0.5:
            # No speed data available — fall back to pure base score
            return base_score
        # With speed data: balanced approach
        return base_score * 0.5 + speed_score * 0.5


# ---------------------------------------------------------------------------
# RouteScorer — weighted aggregator (R3.2)
# ---------------------------------------------------------------------------


class RouteScorer:
    """Pure, deterministic route scorer (R6).

    Computes per-axis metrics for a candidate route and combines them into a
    single weighted total via dot product with the supplied weight vector.

    Requirements: R3.2, R6.1, R6.2
    Design reference: Components and Interfaces / Interface sketch
    """

    def score(
        self,
        c: Candidate,
        w: Weights,
        *,
        elevation_data: list[float] | None = None,
        sample_results: list[LandUseResult] | None = None,
        intent_kind: str | None = None,
    ) -> ScoredCandidate:
        """Score a candidate route against the given weight vector.

        Args:
            c:               A Candidate with decoded ``points``.
            w:               Weight vector (four non-negative components summing to 1.0).
            elevation_data:  Elevation values per polyline point, or None if unavailable.
                             If None, falls back to ``c.elevation_data`` (from polyline
                             decoding).
            sample_results:  Pre-fetched LandUseResult objects per sample point, or None
                             if unavailable.
            intent_kind:     The classified intent ("scenic", "fun", "blend") — used
                             by the street-quality metric to adjust speed scoring.

        Returns:
            A ScoredCandidate containing per-axis scores, the weighted total, and
            the list of degraded axes.
        """
        length_m = float(c.summary.length_m)

        # --- Per-axis metrics ---
        curvature_score = compute_curvature(c.points, length_m)

        # Use explicitly passed elevation_data, or fall back to candidate's own data
        effective_elevation = elevation_data if elevation_data is not None else c.elevation_data
        elevation_score, elevation_degraded = compute_elevation(effective_elevation, length_m)

        # Nature: if no sample_results provided, treat as fully unavailable
        if sample_results is None:
            nature_score, nature_degraded = 0.5, ["nature"]
        else:
            nature_score, nature_degraded = compute_nature_proximity(sample_results, length_m)

        street_quality_score = compute_street_quality(c.spans, length_m, intent_kind=intent_kind)

        # --- Weighted total (dot product) ---
        total = (
            w.curvature * curvature_score
            + w.elevation * elevation_score
            + w.nature * nature_score
            + w.street_quality * street_quality_score
        )

        # --- Merge degraded lists ---
        degraded = elevation_degraded + nature_degraded

        scores = {
            "curvature": curvature_score,
            "elevation": elevation_score,
            "nature": nature_score,
            "street_quality": street_quality_score,
            "total": total,
        }

        return ScoredCandidate(candidate=c, scores=scores, degraded=degraded)
