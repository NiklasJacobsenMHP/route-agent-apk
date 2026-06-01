"""
Unit tests for routeagent.src.config

Validates:
  - Each preset weight vector sums to exactly 1.0
  - The sporty+fun adjusted weights equal (0.55, 0.45, 0.00, 0.00)
  - No weight component is negative in any preset
  - All numeric tunables are positive

Requirements: R7, R8
"""

import math
import sys
import os

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ALL_PRESETS = list(config.WEIGHT_PRESETS.items())


# ---------------------------------------------------------------------------
# Weight preset tests
# ---------------------------------------------------------------------------

class TestWeightPresets:
    """Tests for the default weight preset table."""

    def test_fun_preset_sums_to_one(self):
        w = config.WEIGHT_PRESETS["fun"]
        total = w.curvature + w.elevation + w.nature + w.street_quality
        assert math.isclose(total, 1.0, abs_tol=1e-9), f"fun preset sums to {total}"

    def test_scenic_preset_sums_to_one(self):
        w = config.WEIGHT_PRESETS["scenic"]
        total = w.curvature + w.elevation + w.nature + w.street_quality
        assert math.isclose(total, 1.0, abs_tol=1e-9), f"scenic preset sums to {total}"

    def test_blend_preset_sums_to_one(self):
        w = config.WEIGHT_PRESETS["blend"]
        total = w.curvature + w.elevation + w.nature + w.street_quality
        assert math.isclose(total, 1.0, abs_tol=1e-9), f"blend preset sums to {total}"

    def test_fun_preset_no_negative_components(self):
        w = config.WEIGHT_PRESETS["fun"]
        assert w.curvature >= 0.0
        assert w.elevation >= 0.0
        assert w.nature >= 0.0
        assert w.street_quality >= 0.0

    def test_scenic_preset_no_negative_components(self):
        w = config.WEIGHT_PRESETS["scenic"]
        assert w.curvature >= 0.0
        assert w.elevation >= 0.0
        assert w.nature >= 0.0
        assert w.street_quality >= 0.0

    def test_blend_preset_no_negative_components(self):
        w = config.WEIGHT_PRESETS["blend"]
        assert w.curvature >= 0.0
        assert w.elevation >= 0.0
        assert w.nature >= 0.0
        assert w.street_quality >= 0.0

    def test_all_three_presets_present(self):
        assert set(config.WEIGHT_PRESETS.keys()) == {"fun", "scenic", "blend"}

    def test_fun_preset_exact_values(self):
        w = config.WEIGHT_PRESETS["fun"]
        assert math.isclose(w.curvature, 0.40, abs_tol=1e-9)
        assert math.isclose(w.elevation, 0.30, abs_tol=1e-9)
        assert math.isclose(w.nature, 0.15, abs_tol=1e-9)
        assert math.isclose(w.street_quality, 0.15, abs_tol=1e-9)

    def test_scenic_preset_exact_values(self):
        w = config.WEIGHT_PRESETS["scenic"]
        assert math.isclose(w.curvature, 0.10, abs_tol=1e-9)
        assert math.isclose(w.elevation, 0.10, abs_tol=1e-9)
        assert math.isclose(w.nature, 0.50, abs_tol=1e-9)
        assert math.isclose(w.street_quality, 0.30, abs_tol=1e-9)

    def test_blend_preset_exact_values(self):
        w = config.WEIGHT_PRESETS["blend"]
        assert math.isclose(w.curvature, 0.25, abs_tol=1e-9)
        assert math.isclose(w.elevation, 0.25, abs_tol=1e-9)
        assert math.isclose(w.nature, 0.25, abs_tol=1e-9)
        assert math.isclose(w.street_quality, 0.25, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# Sporty + fun adjusted weights (R7.1)
# ---------------------------------------------------------------------------

class TestSportyFunWeights:
    """Tests for the sporty+fun adjusted weight vector (R7.1)."""

    def test_sporty_fun_curvature(self):
        assert math.isclose(config.SPORTY_FUN_WEIGHTS.curvature, 0.55, abs_tol=1e-9)

    def test_sporty_fun_elevation(self):
        assert math.isclose(config.SPORTY_FUN_WEIGHTS.elevation, 0.45, abs_tol=1e-9)

    def test_sporty_fun_nature_is_zero(self):
        assert math.isclose(config.SPORTY_FUN_WEIGHTS.nature, 0.00, abs_tol=1e-9)

    def test_sporty_fun_street_quality_is_zero(self):
        assert math.isclose(config.SPORTY_FUN_WEIGHTS.street_quality, 0.00, abs_tol=1e-9)

    def test_sporty_fun_sums_to_one(self):
        w = config.SPORTY_FUN_WEIGHTS
        total = w.curvature + w.elevation + w.nature + w.street_quality
        assert math.isclose(total, 1.0, abs_tol=1e-9), f"sporty+fun weights sum to {total}"

    def test_sporty_fun_no_negative_components(self):
        w = config.SPORTY_FUN_WEIGHTS
        assert w.curvature >= 0.0
        assert w.elevation >= 0.0
        assert w.nature >= 0.0
        assert w.street_quality >= 0.0

    def test_sporty_fun_is_fun_plus_adjustment(self):
        """Verify the sporty adjustment is exactly +0.15 curvature, +0.15 elevation,
        −0.15 nature, −0.15 street_quality relative to the fun preset."""
        fun = config.WEIGHT_PRESETS["fun"]
        sporty = config.SPORTY_FUN_WEIGHTS
        assert math.isclose(sporty.curvature, fun.curvature + 0.15, abs_tol=1e-9)
        assert math.isclose(sporty.elevation, fun.elevation + 0.15, abs_tol=1e-9)
        assert math.isclose(sporty.nature, fun.nature - 0.15, abs_tol=1e-9)
        assert math.isclose(sporty.street_quality, fun.street_quality - 0.15, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# Numeric tunables
# ---------------------------------------------------------------------------

class TestTunables:
    """All numeric tunables must be positive (R8)."""

    def test_curv_ref_positive(self):
        assert config.CURV_REF > 0

    def test_elev_ref_positive(self):
        assert config.ELEV_REF > 0

    def test_score_threshold_positive(self):
        assert config.SCORE_THRESHOLD > 0

    def test_score_threshold_in_unit_interval(self):
        assert 0.0 < config.SCORE_THRESHOLD <= 1.0

    def test_max_iters_positive(self):
        assert config.MAX_ITERS > 0

    def test_detour_budget_positive(self):
        assert config.DETOUR_BUDGET > 0

    def test_detour_budget_greater_than_one(self):
        # A budget of 1.40 means +40 % over fastest; must be > 1.0 to allow any detour.
        assert config.DETOUR_BUDGET > 1.0

    def test_sample_spacing_positive(self):
        assert config.SAMPLE_SPACING_M > 0

    def test_here_route_timeout_positive(self):
        assert config.HERE_ROUTE_TIMEOUT_S > 0

    def test_here_landuse_timeout_positive(self):
        assert config.HERE_LANDUSE_TIMEOUT_S > 0

    def test_score_threshold_default_value(self):
        assert math.isclose(config.SCORE_THRESHOLD, 0.6, abs_tol=1e-9)

    def test_max_iters_default_value(self):
        assert config.MAX_ITERS == 2

    def test_detour_budget_default_value(self):
        assert math.isclose(config.DETOUR_BUDGET, 1.40, abs_tol=1e-9)

    def test_sample_spacing_default_value(self):
        assert config.SAMPLE_SPACING_M == 250

    def test_here_route_timeout_default_value(self):
        assert config.HERE_ROUTE_TIMEOUT_S == 10

    def test_here_landuse_timeout_default_value(self):
        assert config.HERE_LANDUSE_TIMEOUT_S == 5


# ---------------------------------------------------------------------------
# Weights dataclass validation
# ---------------------------------------------------------------------------

class TestWeightsDataclass:
    """Tests for the Weights dataclass invariant enforcement."""

    def test_weights_rejects_negative_component(self):
        import pytest
        with pytest.raises(ValueError, match="must be >= 0"):
            config.Weights(curvature=-0.1, elevation=0.4, nature=0.4, street_quality=0.3)

    def test_weights_rejects_sum_not_one(self):
        import pytest
        with pytest.raises(ValueError, match="sum to 1.0"):
            config.Weights(curvature=0.3, elevation=0.3, nature=0.3, street_quality=0.3)

    def test_weights_accepts_valid_vector(self):
        w = config.Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        assert w.curvature == 0.25
