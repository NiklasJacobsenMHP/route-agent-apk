"""
Unit tests for routeagent.src.advisory

Validates:
  - is_fun_oriented returns True for intent.kind == "fun"
  - is_fun_oriented returns True for blend with curvature + elevation > 0.5
  - is_fun_oriented returns False for blend with curvature + elevation <= 0.5
  - is_fun_oriented returns False for scenic and comfort intents

Requirements: R1.3, R2.4
Design reference: Architecture / Fun-oriented determination
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from advisory import is_fun_oriented
from config import Weights
from models import Intent


class TestIsFunOriented:
    """Tests for the is_fun_oriented predicate."""

    def test_fun_intent_is_fun_oriented(self):
        """intent.kind == 'fun' is always fun-oriented."""
        intent = Intent(
            kind="fun",
            weights=Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is True

    def test_blend_high_curvature_elevation_is_fun_oriented(self):
        """blend with curvature + elevation > 0.5 is fun-oriented."""
        intent = Intent(
            kind="blend",
            weights=Weights(curvature=0.35, elevation=0.25, nature=0.20, street_quality=0.20),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is True

    def test_blend_equal_half_is_not_fun_oriented(self):
        """blend with curvature + elevation == 0.5 is NOT fun-oriented (strictly >)."""
        intent = Intent(
            kind="blend",
            weights=Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is False

    def test_blend_low_curvature_elevation_is_not_fun_oriented(self):
        """blend with curvature + elevation < 0.5 is not fun-oriented."""
        intent = Intent(
            kind="blend",
            weights=Weights(curvature=0.20, elevation=0.20, nature=0.30, street_quality=0.30),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is False

    def test_scenic_is_not_fun_oriented(self):
        """scenic intent is never fun-oriented."""
        intent = Intent(
            kind="scenic",
            weights=Weights(curvature=0.10, elevation=0.10, nature=0.50, street_quality=0.30),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is False

    def test_comfort_is_not_fun_oriented(self):
        """comfort intent is never fun-oriented."""
        intent = Intent(
            kind="comfort",
            weights=Weights(curvature=0.05, elevation=0.05, nature=0.10, street_quality=0.80),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is False

    def test_blend_just_above_half_is_fun_oriented(self):
        """blend with curvature + elevation just above 0.5 is fun-oriented."""
        intent = Intent(
            kind="blend",
            weights=Weights(curvature=0.30, elevation=0.21, nature=0.25, street_quality=0.24),
            assumed_default=False,
        )
        assert is_fun_oriented(intent) is True

    def test_fun_with_assumed_default_still_fun_oriented(self):
        """fun intent is fun-oriented regardless of assumed_default flag."""
        intent = Intent(
            kind="fun",
            weights=Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15),
            assumed_default=True,
        )
        assert is_fun_oriented(intent) is True


class TestNewConfigTunables:
    """Tests for the new weather and thermal config tunables."""

    def test_weather_sample_spacing_positive(self):
        import config
        assert config.WEATHER_SAMPLE_SPACING_M > 0

    def test_weather_timeout_positive(self):
        import config
        assert config.WEATHER_TIMEOUT_S > 0

    def test_weather_risk_categories_non_empty(self):
        import config
        assert len(config.WEATHER_RISK_CATEGORIES) > 0

    def test_weather_risk_categories_contains_expected(self):
        import config
        expected = {"precipitation", "snow_ice", "reduced_visibility", "high_wind"}
        assert config.WEATHER_RISK_CATEGORIES == expected

    def test_engine_threshold_positive(self):
        import config
        assert config.ENGINE_OPERATING_THRESHOLD_C > 0

    def test_tire_threshold_positive(self):
        import config
        assert config.TIRE_OPERATING_THRESHOLD_C > 0

    def test_warmup_enabled_default_false(self):
        import config
        assert config.WARMUP_ENABLED is False

    def test_warmup_rate_positive(self):
        import config
        assert config.WARMUP_RATE_C_PER_S > 0


class TestAdvisoryModels:
    """Tests for the Advisory and AdvisoryResult data models."""

    def test_advisory_result_defaults(self):
        from models import AdvisoryResult
        result = AdvisoryResult()
        assert result.advisories == []
        assert result.weather_checked is False
        assert result.thermal_checked is False
        assert result.warmup_waypoint is None

    def test_advisory_creation(self):
        from models import Advisory
        adv = Advisory(type="cold", severity="caution", message="Tires cold")
        assert adv.type == "cold"
        assert adv.severity == "caution"
        assert adv.message == "Tires cold"
        assert adv.affected_segment is None

    def test_advisory_with_segment(self):
        from models import Advisory, Segment
        seg = Segment(start_offset_m=1000.0, end_offset_m=5000.0)
        adv = Advisory(
            type="weather",
            severity="warning",
            message="Rain ahead",
            affected_segment=seg,
        )
        assert adv.affected_segment.start_offset_m == 1000.0
        assert adv.affected_segment.end_offset_m == 5000.0

    def test_vehicle_telemetry_creation(self):
        from models import VehicleTelemetry
        tel = VehicleTelemetry(engine_temp_c=42.0, tire_temp_c=18.0, ambient_temp_c=9.0)
        assert tel.engine_temp_c == 42.0
        assert tel.tire_temp_c == 18.0
        assert tel.ambient_temp_c == 9.0

    def test_vehicle_telemetry_ambient_optional(self):
        from models import VehicleTelemetry
        tel = VehicleTelemetry(engine_temp_c=80.0, tire_temp_c=30.0)
        assert tel.ambient_temp_c is None

    def test_waypoint_creation(self):
        from models import Waypoint
        wp = Waypoint(lat=48.1, lng=11.5, offset_m=4200.0, eta_s=360.0)
        assert wp.lat == 48.1
        assert wp.lng == 11.5
        assert wp.offset_m == 4200.0
        assert wp.eta_s == 360.0

    def test_advisory_result_with_advisories(self):
        from models import Advisory, AdvisoryResult
        advs = [
            Advisory(type="cold", severity="caution", message="Engine cold"),
            Advisory(type="weather", severity="warning", message="Rain"),
        ]
        result = AdvisoryResult(
            advisories=advs,
            weather_checked=True,
            thermal_checked=True,
        )
        assert len(result.advisories) == 2
        assert result.weather_checked is True
        assert result.thermal_checked is True
