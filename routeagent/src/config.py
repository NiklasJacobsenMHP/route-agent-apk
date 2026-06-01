"""
Route Shaping Agent — centralized configuration.

All tunables and default weight presets live here so that the rest of the
codebase has a single import point and tests can assert invariants in one place.

Requirements: R7, R8
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------

# Reference curvature for normalization (deg/km).
# A mountain-pass road typically reaches ~500 deg/km; a straight motorway ≈ 0.
CURV_REF: float = 500.0  # deg/km

# Reference elevation change for normalization (m/km).
# Hilly roads typically reach ~8 m/km cumulative gain+loss per km.
ELEV_REF: float = 8.0  # m/km

# Weighted-score threshold above which reshaping stops early.
SCORE_THRESHOLD: float = 0.45

# Maximum number of reshaping iterations per request.
MAX_ITERS: int = 2

# Maximum allowed route distance relative to the fastest route (1.40 = +40 %).
DETOUR_BUDGET: float = 1.40

# Spacing between sampled points when querying land-use / nature proximity.
SAMPLE_SPACING_M: int = 250  # metres

# Per-call timeouts for HERE API tools (seconds).
HERE_ROUTE_TIMEOUT_S: int = 10
HERE_LANDUSE_TIMEOUT_S: int = 5
HERE_AUTOSUGGEST_TIMEOUT_S: int = 5

# Maximum number of place suggestions returned for an autosuggest query.
AUTOSUGGEST_MAX_RESULTS: int = 5


# ---------------------------------------------------------------------------
# Weather and thermal tunables (Vehicle & Environment Awareness)
# ---------------------------------------------------------------------------

# Spacing between sampled points when querying weather along the route polyline.
WEATHER_SAMPLE_SPACING_M: int = 500  # metres

# Timeout for the weather data source (seconds).
WEATHER_TIMEOUT_S: int = 5

# Set of weather risk categories that trigger an advisory.
WEATHER_RISK_CATEGORIES: frozenset[str] = frozenset(
    {"precipitation", "snow_ice", "reduced_visibility", "high_wind"}
)

# Engine operating temperature threshold (°C).
ENGINE_OPERATING_THRESHOLD_C: float = 80.0

# Tire operating temperature threshold (°C).
TIRE_OPERATING_THRESHOLD_C: float = 30.0

# Whether the warm-up waypoint capability is enabled (stretch, default off).
WARMUP_ENABLED: bool = False

# Warm-up rate in °C per second (used by the linear warm-up model).
WARMUP_RATE_C_PER_S: float = 0.1


# ---------------------------------------------------------------------------
# Weight presets
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Weights:
    """
    A weight vector for the four scoring axes.

    Invariant: all components are in [0.0, 1.0] and sum to exactly 1.0.
    """

    curvature: float
    elevation: float
    nature: float
    street_quality: float

    def __post_init__(self) -> None:
        for field, value in (
            ("curvature", self.curvature),
            ("elevation", self.elevation),
            ("nature", self.nature),
            ("street_quality", self.street_quality),
        ):
            if value < 0.0:
                raise ValueError(f"Weight component '{field}' must be >= 0, got {value}")
        total = self.curvature + self.elevation + self.nature + self.street_quality
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"Weight components must sum to 1.0, got {total}")


# Baseline presets — before any sporty adjustment (R7.1).
# The `fun` preset keeps nature and street_quality each at 0.15 so that the
# sporty adjustment (−0.15 from each) can never drive a component negative.
WEIGHT_PRESETS: dict[Literal["fun", "scenic", "blend", "comfort"], Weights] = {
    "fun": Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15),
    "scenic": Weights(curvature=0.10, elevation=0.10, nature=0.50, street_quality=0.30),
    "blend": Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25),
    "comfort": Weights(curvature=0.05, elevation=0.05, nature=0.10, street_quality=0.80),
}

# Sporty + fun adjusted weights (R7.1):
# curvature +0.15, elevation +0.15, nature −0.15, street_quality −0.15.
SPORTY_FUN_WEIGHTS: Weights = Weights(
    curvature=0.55,
    elevation=0.45,
    nature=0.00,
    street_quality=0.00,
)
