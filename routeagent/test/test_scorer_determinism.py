"""
Determinism tests for the route scoring metrics.

Validates Property 2 (Scoring Determinism):
  - Identical polyline input → bit-identical curvature across repeated calls
  - Identical polyline input → bit-identical street_quality across repeated calls
  - Identical polyline + identical mock external data → identical elevation
  - Identical polyline + identical mock external data → identical nature
  - Unavailable external data → deterministic 0.5 fallback for elevation
  - Unavailable external data → deterministic 0.5 fallback for nature

**Validates: Requirements 6.2**
Design reference: Correctness Properties / Property 2
"""

from __future__ import annotations

import sys
import os

import pytest

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from scorer import (
    compute_curvature,
    compute_elevation,
    compute_nature_proximity,
    compute_street_quality,
)
from models import LandUseResult, Span


# ---------------------------------------------------------------------------
# Realistic test fixtures
# ---------------------------------------------------------------------------

# A realistic polyline with multiple points simulating a winding road
# (roughly a route through hilly terrain with curves)
REALISTIC_POINTS: list[tuple[float, float]] = [
    (48.8566, 2.3522),   # Paris area start
    (48.8580, 2.3540),
    (48.8595, 2.3510),   # slight curve left
    (48.8610, 2.3530),   # curve right
    (48.8630, 2.3505),   # curve left
    (48.8645, 2.3545),   # sharp curve right
    (48.8660, 2.3520),   # curve left
    (48.8680, 2.3560),   # curve right
    (48.8700, 2.3535),   # curve left
    (48.8720, 2.3570),   # curve right
    (48.8740, 2.3550),   # curve left
    (48.8760, 2.3590),   # curve right
    (48.8780, 2.3565),   # curve left
    (48.8800, 2.3600),   # curve right
    (48.8820, 2.3580),   # final stretch
]

REALISTIC_LENGTH_M: float = 3200.0

# Realistic spans with mixed street attributes
REALISTIC_SPANS: list[Span] = [
    Span(offset=0, length=400, names=[{"value": "Rue de Rivoli"}], street_attributes=[]),
    Span(offset=1, length=350, names=[{"value": "Boulevard Haussmann"}], street_attributes=[]),
    Span(offset=3, length=500, names=[{"value": "A1"}], street_attributes=["controlledAccess", "motorway"]),
    Span(offset=5, length=600, names=[{"value": "D301"}], street_attributes=[]),
    Span(offset=7, length=450, names=[{"value": "Tunnel de la Défense"}], street_attributes=["tunnel"]),
    Span(offset=9, length=300, names=[{"value": "Route Forestière"}], street_attributes=[]),
    Span(offset=11, length=350, names=[{"value": "Chemin des Vignes"}], street_attributes=[]),
    Span(offset=13, length=250, names=[{"value": "Rue du Château"}], street_attributes=[]),
]

# Realistic elevation data (one value per polyline point)
REALISTIC_ELEVATION: list[float] = [
    35.0, 37.5, 42.0, 45.5, 50.0, 48.0, 52.5, 55.0,
    60.0, 57.5, 63.0, 65.5, 62.0, 68.0, 70.5,
]

# Realistic land-use results (one per sample point)
REALISTIC_LANDUSE: list[LandUseResult] = [
    LandUseResult(items=[{"distance": 120, "title": "Parc Monceau"}], is_available=True),
    LandUseResult(items=[{"distance": 350, "title": "Jardin des Tuileries"}], is_available=True),
    LandUseResult(items=[], is_available=True),
    LandUseResult(items=[{"distance": 80, "title": "Bois de Boulogne"}], is_available=True),
    LandUseResult(items=[{"distance": 450, "title": "Lac Inférieur"}], is_available=True),
    LandUseResult(items=[{"distance": 200, "title": "Forêt de Saint-Germain"}], is_available=True),
]


# ---------------------------------------------------------------------------
# Curvature determinism (unconditional — pure function of polyline)
# ---------------------------------------------------------------------------

class TestCurvatureDeterminism:
    """compute_curvature must be bit-for-bit reproducible for identical inputs."""

    def test_repeated_calls_produce_identical_results(self):
        """Call compute_curvature 10 times with the same inputs → all bit-identical."""
        results = [
            compute_curvature(REALISTIC_POINTS, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        # Use strict == (not pytest.approx) to assert bit-identical results
        first = results[0]
        for i, result in enumerate(results[1:], start=1):
            assert result == first, (
                f"Call {i} produced {result}, expected bit-identical {first}"
            )


# ---------------------------------------------------------------------------
# Street-quality determinism (unconditional — pure function of spans)
# ---------------------------------------------------------------------------

class TestStreetQualityDeterminism:
    """compute_street_quality must be bit-for-bit reproducible for identical inputs."""

    def test_repeated_calls_produce_identical_results(self):
        """Call compute_street_quality 10 times with the same inputs → all bit-identical."""
        results = [
            compute_street_quality(REALISTIC_SPANS, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        first = results[0]
        for i, result in enumerate(results[1:], start=1):
            assert result == first, (
                f"Call {i} produced {result}, expected bit-identical {first}"
            )


# ---------------------------------------------------------------------------
# Elevation determinism (given same external data)
# ---------------------------------------------------------------------------

class TestElevationDeterminism:
    """compute_elevation must be deterministic given the same external data."""

    def test_repeated_calls_with_same_data_produce_identical_results(self):
        """Call compute_elevation 10 times with the same elevation_data → all bit-identical."""
        results = [
            compute_elevation(REALISTIC_ELEVATION, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        first = results[0]
        for i, result in enumerate(results[1:], start=1):
            assert result == first, (
                f"Call {i} produced {result}, expected bit-identical {first}"
            )

    def test_unavailable_data_produces_deterministic_fallback(self):
        """Call compute_elevation(None, ...) 10 times → all return exactly (0.5, ['elevation'])."""
        results = [
            compute_elevation(None, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        for i, result in enumerate(results):
            assert result == (0.5, ["elevation"]), (
                f"Call {i} produced {result}, expected (0.5, ['elevation'])"
            )


# ---------------------------------------------------------------------------
# Nature-proximity determinism (given same external data)
# ---------------------------------------------------------------------------

class TestNatureProximityDeterminism:
    """compute_nature_proximity must be deterministic given the same external data."""

    def test_repeated_calls_with_same_data_produce_identical_results(self):
        """Call compute_nature_proximity 10 times with the same LandUseResult list → all bit-identical."""
        results = [
            compute_nature_proximity(REALISTIC_LANDUSE, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        first = results[0]
        for i, result in enumerate(results[1:], start=1):
            assert result == first, (
                f"Call {i} produced {result}, expected bit-identical {first}"
            )

    def test_all_unavailable_produces_deterministic_fallback(self):
        """Call compute_nature_proximity with all-unavailable results 10 times → all return exactly (0.5, ['nature'])."""
        unavailable_results = [LandUseResult.unavailable() for _ in range(6)]
        results = [
            compute_nature_proximity(unavailable_results, REALISTIC_LENGTH_M)
            for _ in range(10)
        ]
        for i, result in enumerate(results):
            assert result == (0.5, ["nature"]), (
                f"Call {i} produced {result}, expected (0.5, ['nature'])"
            )
