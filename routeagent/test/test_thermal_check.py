"""
Unit tests for routeagent.src.thermal_check

Validates:
  - Below-threshold: both engine and tire below → cold advisory naming both
  - Below-threshold: only engine below → advisory names engine only
  - Below-threshold: only tire below → advisory names tire only
  - At-threshold: engine == 80.0 and tire == 30.0 → no advisory
  - Absent telemetry: None → thermal_checked=false, no advisory

Requirements: R2.1, R2.2, R2.3
Design reference: Components and Interfaces / ThermalCheck
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thermal_check import thermal_check
from models import VehicleTelemetry


class TestThermalCheckBelowThreshold:
    """Tests for below-threshold telemetry producing cold advisories."""

    def test_both_below_threshold(self):
        """Both engine and tire below threshold → cold advisory naming both."""
        telemetry = VehicleTelemetry(engine_temp_c=42.0, tire_temp_c=18.0)
        advisories, thermal_checked = thermal_check(telemetry)

        assert thermal_checked is True
        assert len(advisories) == 1
        adv = advisories[0]
        assert adv.type == "cold"
        assert adv.severity == "caution"
        assert "engine_temp_c=42.0" in adv.message
        assert "tire_temp_c=18.0" in adv.message

    def test_only_engine_below_threshold(self):
        """Only engine below threshold → advisory names engine only."""
        telemetry = VehicleTelemetry(engine_temp_c=50.0, tire_temp_c=35.0)
        advisories, thermal_checked = thermal_check(telemetry)

        assert thermal_checked is True
        assert len(advisories) == 1
        adv = advisories[0]
        assert adv.type == "cold"
        assert adv.severity == "caution"
        assert "engine_temp_c=50.0" in adv.message
        assert "tire_temp_c" not in adv.message

    def test_only_tire_below_threshold(self):
        """Only tire below threshold → advisory names tire only."""
        telemetry = VehicleTelemetry(engine_temp_c=90.0, tire_temp_c=20.0)
        advisories, thermal_checked = thermal_check(telemetry)

        assert thermal_checked is True
        assert len(advisories) == 1
        adv = advisories[0]
        assert adv.type == "cold"
        assert adv.severity == "caution"
        assert "tire_temp_c=20.0" in adv.message
        assert "engine_temp_c" not in adv.message


class TestThermalCheckAtThreshold:
    """Tests for at-threshold telemetry producing no advisory."""

    def test_at_threshold_no_advisory(self):
        """Engine == 80.0 and tire == 30.0 → no advisory (at threshold is OK)."""
        telemetry = VehicleTelemetry(engine_temp_c=80.0, tire_temp_c=30.0)
        advisories, thermal_checked = thermal_check(telemetry)

        assert thermal_checked is True
        assert len(advisories) == 0

    def test_above_threshold_no_advisory(self):
        """Both above threshold → no advisory."""
        telemetry = VehicleTelemetry(engine_temp_c=95.0, tire_temp_c=45.0)
        advisories, thermal_checked = thermal_check(telemetry)

        assert thermal_checked is True
        assert len(advisories) == 0


class TestThermalCheckAbsentTelemetry:
    """Tests for absent telemetry producing thermal_checked=false."""

    def test_none_telemetry(self):
        """None passed → thermal_checked=false, no advisory."""
        advisories, thermal_checked = thermal_check(None)

        assert thermal_checked is False
        assert len(advisories) == 0
