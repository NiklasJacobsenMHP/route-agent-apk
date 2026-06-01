"""
Unit tests for vehicle profile and sporty weight adjustment.

Tests the apply_sporty_adjustment function (R7.1) and the
should_avoid_winding_roads function (R7.2).

Requirements: R7.1, R7.2
Design reference: Data Models / Default weight presets
"""

from __future__ import annotations

import sys
import os

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from config import Weights, WEIGHT_PRESETS, SPORTY_FUN_WEIGHTS
from models import Intent
from vehicle import VehicleProfile, apply_sporty_adjustment, should_avoid_winding_roads


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fun_intent() -> Intent:
    """Create a fun intent with default fun weights."""
    return Intent(kind="fun", weights=WEIGHT_PRESETS["fun"], assumed_default=False)


def _make_scenic_intent() -> Intent:
    """Create a scenic intent with default scenic weights."""
    return Intent(kind="scenic", weights=WEIGHT_PRESETS["scenic"], assumed_default=False)


def _make_blend_intent() -> Intent:
    """Create a blend intent with default blend weights."""
    return Intent(kind="blend", weights=WEIGHT_PRESETS["blend"], assumed_default=False)


# ---------------------------------------------------------------------------
# Tests — apply_sporty_adjustment (R7.1)
# ---------------------------------------------------------------------------

class TestApplySportyAdjustment:
    """Tests for the sporty-profile weight adjustment function."""

    def test_sporty_fun_adjusts_weights(self):
        """Sporty + fun → weights become (0.55, 0.45, 0.00, 0.00)."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.weights.curvature == 0.55
        assert result.weights.elevation == 0.45
        assert result.weights.nature == 0.00
        assert result.weights.street_quality == 0.00

    def test_sporty_scenic_unchanged(self):
        """Sporty + scenic → weights unchanged."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_scenic_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.weights == intent.weights
        assert result.kind == "scenic"

    def test_sporty_blend_unchanged(self):
        """Sporty + blend → weights unchanged."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_blend_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.weights == intent.weights
        assert result.kind == "blend"

    def test_standard_fun_unchanged(self):
        """Standard + fun → weights unchanged."""
        vehicle = VehicleProfile(type="standard")
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.weights == intent.weights
        assert result.kind == "fun"

    def test_no_vehicle_unchanged(self):
        """No vehicle (None) → weights unchanged."""
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, None)

        assert result.weights == intent.weights
        assert result.kind == "fun"

    def test_adjusted_weights_sum_to_one(self):
        """Adjusted weights sum to 1.0."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        total = (
            result.weights.curvature
            + result.weights.elevation
            + result.weights.nature
            + result.weights.street_quality
        )
        assert abs(total - 1.0) < 1e-9

    def test_no_component_negative_after_adjustment(self):
        """No component is negative after adjustment."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.weights.curvature >= 0.0
        assert result.weights.elevation >= 0.0
        assert result.weights.nature >= 0.0
        assert result.weights.street_quality >= 0.0

    def test_preserves_intent_kind(self):
        """Sporty adjustment preserves the intent kind."""
        vehicle = VehicleProfile(type="sporty")
        intent = _make_fun_intent()

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.kind == "fun"

    def test_preserves_assumed_default_flag(self):
        """Sporty adjustment preserves the assumed_default flag."""
        vehicle = VehicleProfile(type="sporty")
        intent = Intent(kind="fun", weights=WEIGHT_PRESETS["fun"], assumed_default=True)

        result = apply_sporty_adjustment(intent, vehicle)

        assert result.assumed_default is True


# ---------------------------------------------------------------------------
# Tests — should_avoid_winding_roads (R7.2)
# ---------------------------------------------------------------------------

class TestShouldAvoidWindingRoads:
    """Tests for the winding-road avoidance function."""

    def test_sporty_profile_never_avoids_winding_roads(self):
        """Sporty profile → should_avoid_winding_roads returns False."""
        vehicle = VehicleProfile(type="sporty")

        assert should_avoid_winding_roads(vehicle) is False

    def test_standard_profile_avoids_winding_roads(self):
        """Standard profile → should_avoid_winding_roads returns True."""
        vehicle = VehicleProfile(type="standard")

        assert should_avoid_winding_roads(vehicle) is True

    def test_no_vehicle_avoids_winding_roads(self):
        """No vehicle (None) → should_avoid_winding_roads returns True."""
        assert should_avoid_winding_roads(None) is True

    def test_other_vehicle_type_avoids_winding_roads(self):
        """Other vehicle types → should_avoid_winding_roads returns True."""
        vehicle = VehicleProfile(type="suv")

        assert should_avoid_winding_roads(vehicle) is True
