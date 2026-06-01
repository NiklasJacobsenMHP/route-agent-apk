"""
Route Shaping Agent — Advisory Stage orchestration.

Runs weather and thermal checks for fun-oriented routes, assembling the
combined AdvisoryResult. Both providers fail safe independently — if one
fails, the other still runs.

Requirements: R1.3, R2.4, R3.1, R3.3
Design reference: Components and Interfaces / AdvisoryStage
"""

from __future__ import annotations

from typing import Optional

from advisory import is_fun_oriented
from config import WARMUP_ENABLED
from models import AdvisoryResult, Advisory, Candidate, Intent, VehicleTelemetry
from thermal_check import thermal_check
from warmup_estimator import estimate_warmup
from weather_provider import weather_along, WeatherSourceCallable


class AdvisoryStage:
    """
    Orchestrates advisory checks (weather and thermal) for a selected route.

    The stage gates on `is_fun_oriented(intent)`: when the route is not
    fun-oriented, it returns an empty AdvisoryResult with both flags set to
    False (skipped, not failed). When fun-oriented, it runs both checks
    independently and assembles the combined result.

    Both providers fail safe — if one raises or times out, the other still
    runs and the overall routing response is not affected.

    Requirements: R1.3, R2.4, R3.1, R3.3
    Design reference: Components and Interfaces / AdvisoryStage
    """

    def __init__(self, weather_source: Optional[WeatherSourceCallable] = None) -> None:
        """
        Initialize the AdvisoryStage.

        Args:
            weather_source: Async callable for querying weather conditions.
                If None, weather check will be skipped (weather_checked=False).
        """
        self._weather_source = weather_source

    async def run(
        self,
        route: Candidate,
        intent: Intent,
        telemetry: Optional[VehicleTelemetry],
    ) -> AdvisoryResult:
        """
        Run advisory checks for the selected route.

        Gates on `is_fun_oriented(intent)`:
          - When false: returns empty advisories with both flags False (skipped).
          - When true: runs thermal and weather checks, collects advisories,
            sets flags, and assembles AdvisoryResult.

        Args:
            route: The selected route candidate.
            intent: The parsed driving intent.
            telemetry: Optional vehicle telemetry block.

        Returns:
            AdvisoryResult with collected advisories and check status flags.

        Requirements: R1.3, R2.4, R3.1, R3.3
        Design reference: Components and Interfaces / AdvisoryStage
        """
        if not is_fun_oriented(intent):
            return AdvisoryResult(
                advisories=[],
                weather_checked=False,
                thermal_checked=False,
            )

        # Run thermal check (pure, synchronous, never raises)
        thermal_advisories, thermal_checked = thermal_check(telemetry)

        # Run weather check (async, timeout-bounded, fail-safe)
        weather_advisories: list[Advisory] = []
        weather_checked: bool = False

        if self._weather_source is not None:
            weather_advisories, weather_checked = await weather_along(
                route.points,
                float(route.summary.length_m),
                self._weather_source,
            )
        # If no weather source configured, weather_checked stays False (skipped)

        # Collect all advisories into a single list
        all_advisories = thermal_advisories + weather_advisories

        # Run warm-up estimator if enabled and a cold warning was produced (R4.1)
        warmup_waypoint = None
        if thermal_advisories:
            warmup_waypoint = estimate_warmup(telemetry, route)

        return AdvisoryResult(
            advisories=all_advisories,
            weather_checked=weather_checked,
            thermal_checked=thermal_checked,
            warmup_waypoint=warmup_waypoint,
        )
