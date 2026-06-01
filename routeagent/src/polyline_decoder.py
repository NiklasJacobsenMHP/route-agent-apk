"""
HERE Flexible Polyline decoder/encoder utilities.

Wraps the official ``flexpolyline`` library to provide a stable, typed interface
for the rest of the agent.  All geometry in the agent flows through these helpers
so that the HERE encoding details are isolated in one place.

Requirements: R3.1 (decode polyline for scoring), R5.2 (polyline passed through
unmodified — the raw string on Candidate.polyline is never touched here; only
Candidate.points is populated).

Design reference: Data Models / Scoring model
"""

from __future__ import annotations

import flexpolyline
from flexpolyline.decoding import decode_header, decode_unsigned_values

from models import Candidate


# Coordinates closer than this (in degrees) are treated as the same point when
# de-duplicating the shared junction between consecutive route sections.
# ~1e-6 deg ≈ 0.1 m, comfortably below HERE's precision-5 (~1.1 m) quantisation.
_JUNCTION_EPSILON = 1e-6


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def decode_with_elevation(encoded: str) -> tuple[list[tuple[float, float]], list[float] | None]:
    """Decode a HERE Flexible Polyline string, returning both 2D points and elevation data.

    If the encoded polyline contains a third dimension (elevation/altitude),
    the elevation values are extracted and returned separately. Otherwise,
    the elevation list is None.

    Args:
        encoded: A non-empty HERE Flexible Polyline encoded string.

    Returns:
        A tuple of:
        - List of ``(lat, lng)`` float tuples.
        - List of elevation floats (one per point), or None if no elevation
          dimension is present in the encoding.

    Raises:
        ValueError: If *encoded* is empty, contains only whitespace, or is not
                    a valid HERE Flexible Polyline string.
    """
    if not encoded or not encoded.strip():
        raise ValueError(
            "Cannot decode an empty or whitespace-only polyline string."
        )

    try:
        raw: list[tuple] = flexpolyline.decode(encoded)
    except Exception as exc:
        raise ValueError(
            f"Invalid HERE Flexible Polyline encoding: {exc}"
        ) from exc

    if not raw:
        raise ValueError(
            "Decoded polyline contains no coordinates."
        )

    # Check if the polyline has a third dimension (elevation)
    points: list[tuple[float, float]] = []
    elevation: list[float] | None = None

    if raw and len(raw[0]) >= 3:
        elevation = []
        for point in raw:
            points.append((point[0], point[1]))
            elevation.append(float(point[2]))
    else:
        for point in raw:
            points.append((point[0], point[1]))

    return points, elevation


def decode(encoded: str) -> list[tuple[float, float]]:
    """Decode a HERE Flexible Polyline string into an ordered list of (lat, lng) tuples.

    Only the first two dimensions (latitude, longitude) are returned even when
    the encoded string carries a third dimension (e.g. elevation).  Elevation
    data, when needed, is sourced separately via the HERE elevation API rather
    than from the polyline itself.

    Args:
        encoded: A non-empty HERE Flexible Polyline encoded string.

    Returns:
        A list of ``(lat, lng)`` float tuples in the order they appear in the
        polyline.  The list contains at least one element for a valid input.

    Raises:
        ValueError: If *encoded* is empty, contains only whitespace, or is not
                    a valid HERE Flexible Polyline string.
    """
    if not encoded or not encoded.strip():
        raise ValueError(
            "Cannot decode an empty or whitespace-only polyline string."
        )

    try:
        raw: list[tuple] = flexpolyline.decode(encoded)
    except Exception as exc:
        raise ValueError(
            f"Invalid HERE Flexible Polyline encoding: {exc}"
        ) from exc

    if not raw:
        raise ValueError(
            "Decoded polyline contains no coordinates."
        )

    # Strip any third dimension (elevation / altitude / level) — keep only
    # (lat, lng) so callers always receive a uniform 2-tuple list.
    return [(point[0], point[1]) for point in raw]


def encode(points: list[tuple[float, float]]) -> str:
    """Re-encode an ordered list of (lat, lng) tuples into a HERE Flexible Polyline string.

    Uses the default precision of 5 decimal places (≈ 1.1 m accuracy), which
    matches the precision HERE uses when returning polylines from its Routing
    API v8.

    Args:
        points: A non-empty list of ``(lat, lng)`` float tuples.

    Returns:
        A HERE Flexible Polyline encoded string.

    Raises:
        ValueError: If *points* is empty.
    """
    if not points:
        raise ValueError("Cannot encode an empty list of points.")

    return flexpolyline.encode(points)


def _read_header(encoded: str):
    """Return the (precision, third_dim, third_dim_precision) header of a polyline."""
    return decode_header(decode_unsigned_values(encoded))


def concat_section_polylines(polylines: list[str]) -> str:
    """Join one HERE Flexible Polyline per route section into a single polyline.

    HERE Routing API v8 splits a route into one *section* per leg between
    stopover waypoints (e.g. when ``via`` waypoints are injected during the
    reshaping pass). Each section carries its own polyline; rendering or scoring
    only the first section drops the rest of the route geometry.

    This joins the sections' geometry end-to-end. Consecutive sections share a
    junction point (the last point of one section equals the first point of the
    next); the duplicate is dropped so the result is a continuous line without
    repeated coordinates. The third dimension (elevation/altitude) and precision
    of the source are preserved by reading the first section's header.

    A single-element list is returned **byte-for-byte unchanged** (R5.2), so the
    common single-section route is never re-encoded.

    Args:
        polylines: Ordered list of HERE Flexible Polyline strings, one per
                   section. Empty strings are ignored.

    Returns:
        A single HERE Flexible Polyline encoded string covering all sections.

    Raises:
        ValueError: If *polylines* contains no non-empty strings, or if a
                    polyline cannot be decoded.
    """
    non_empty = [p for p in polylines if p and p.strip()]
    if not non_empty:
        raise ValueError("Cannot concatenate an empty list of section polylines.")

    # Common case: a single section — pass through untouched (R5.2).
    if len(non_empty) == 1:
        return non_empty[0]

    header = _read_header(non_empty[0])

    merged: list[tuple] = []
    for encoded in non_empty:
        try:
            section_points: list[tuple] = flexpolyline.decode(encoded)
        except Exception as exc:  # noqa: BLE001 — re-raised as ValueError
            raise ValueError(
                f"Invalid HERE Flexible Polyline encoding: {exc}"
            ) from exc

        if not section_points:
            continue

        # Drop the leading point if it coincides with the previous section's
        # trailing point (the shared junction between consecutive sections).
        if merged and _same_point(merged[-1], section_points[0]):
            section_points = section_points[1:]

        merged.extend(section_points)

    if not merged:
        raise ValueError("Concatenated polyline contains no coordinates.")

    return flexpolyline.encode(
        merged,
        precision=header.precision,
        third_dim=header.third_dim,
        third_dim_precision=header.third_dim_precision,
    )


def _same_point(a: tuple, b: tuple) -> bool:
    """True if two decoded points share the same (lat, lng) within epsilon."""
    return abs(a[0] - b[0]) <= _JUNCTION_EPSILON and abs(a[1] - b[1]) <= _JUNCTION_EPSILON


def decode_into_candidate(candidate: Candidate) -> Candidate:
    """Return a new Candidate with the ``points`` field populated from its ``polyline``.

    The original ``Candidate`` is not mutated.  The ``polyline`` field on the
    returned object is byte-identical to the input (R5.2).

    If the polyline contains elevation data (3D encoding), it is extracted and
    stored on the returned Candidate's ``elevation_data`` field.

    Args:
        candidate: A ``Candidate`` whose ``polyline`` field holds a valid HERE
                   Flexible Polyline string.

    Returns:
        A new ``Candidate`` instance identical to the input except that
        ``points`` is populated with the decoded ``(lat, lng)`` tuples and
        ``elevation_data`` is populated if the polyline contained elevation.

    Raises:
        ValueError: If the candidate's polyline cannot be decoded (propagated
                    from :func:`decode`).
    """
    decoded_points, elevation = decode_with_elevation(candidate.polyline)
    return Candidate(
        polyline=candidate.polyline,
        points=decoded_points,
        summary=candidate.summary,
        spans=candidate.spans,
        actions=candidate.actions,
        elevation_data=elevation if elevation is not None else candidate.elevation_data,
    )
