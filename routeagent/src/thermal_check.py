"""
Route Shaping Agent — Thermal readiness check.

Pure function that compares vehicle telemetry temperatures against configured
operating thresholds and emits cold advisories for any below-threshold metrics.

Requirements: R2.1, R2.2, R2.3
Design reference: Components and Interfaces / ThermalCheck
"""

from __future__ import annotations

from typing import Optional

from config import ENGINE_OPERATING_THRESHOLD_C, TIRE_OPERATING_THRESHOLD_C
from models import Advisory, VehicleTelemetry


def thermal_check(
    telemetry: Optional[VehicleTelemetry],
) -> tuple[list[Advisory], bool]:
    """
    Evaluate vehicle thermal readiness against operating thresholds.

    Compares engine and tire temperatures from the telemetry block to their
    respective thresholds. If any metric is below threshold, a single cold
    advisory is emitted naming each below-threshold metric and its value.

    Args:
        telemetry: The vehicle telemetry block from the request, or None if
                   telemetry was not supplied.

    Returns:
        A tuple of (advisories, thermal_checked):
          - advisories: list containing zero or one Advisory of type "cold"
          - thermal_checked: True if the check ran (telemetry present),
                             False if telemetry was absent

    Requirements: R2.1, R2.2, R2.3
    Design reference: Components and Interfaces / ThermalCheck
    """
    if telemetry is None:
        return ([], False)

    below_threshold: list[str] = []

    if telemetry.engine_temp_c < ENGINE_OPERATING_THRESHOLD_C:
        below_threshold.append(
            f"engine_temp_c={telemetry.engine_temp_c} °C (threshold {ENGINE_OPERATING_THRESHOLD_C} °C)"
        )

    if telemetry.tire_temp_c < TIRE_OPERATING_THRESHOLD_C:
        below_threshold.append(
            f"tire_temp_c={telemetry.tire_temp_c} °C (threshold {TIRE_OPERATING_THRESHOLD_C} °C)"
        )

    advisories: list[Advisory] = []
    if below_threshold:
        message = "Cold vehicle: " + "; ".join(below_threshold)
        advisories.append(
            Advisory(type="cold", severity="caution", message=message)
        )

    return (advisories, True)
