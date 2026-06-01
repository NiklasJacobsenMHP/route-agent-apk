"""
Route Shaping Agent — core data models.

Defines the typed data structures used throughout the agent for representing
HERE API responses, route candidates, error conditions, and advisory outputs.

Requirements: R1, R2, R3, R5
Design reference: Components and Interfaces / Interface sketch, Data Models
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

from config import Weights


# ---------------------------------------------------------------------------
# Intent model (output of IntentParser)
# ---------------------------------------------------------------------------

@dataclass
class Intent:
    """
    Parsed driving intent from free-text user input.

    Attributes:
        kind:            One of 'scenic', 'fun', or 'blend'.
        weights:         Weight vector for the four scoring axes (sum == 1.0).
        assumed_default: True when no qualitative signal was detected and the
                         blend default was applied (R1.2).

    Requirements: R1.1, R1.2
    Design reference: Components and Interfaces / Interface sketch
    """

    kind: Literal["scenic", "fun", "blend", "comfort"]
    weights: Weights
    assumed_default: bool


# ---------------------------------------------------------------------------
# HERE API response models
# ---------------------------------------------------------------------------

@dataclass
class RouteSummary:
    """
    Summary statistics for a single route section.

    Attributes:
        duration_s:  Travel time in seconds.
        length_m:    Route length in metres.
        base_duration_s: Base travel time without traffic, in seconds (optional).
    """

    duration_s: int
    length_m: int
    base_duration_s: int | None = None


@dataclass
class Span:
    """
    A polyline segment with associated road attributes.

    Attributes:
        offset:           Index into the polyline point list where this span starts.
        length:           Length of this span in metres.
        names:            Road name entries (each a dict with 'value' and 'language').
        street_attributes: Attribute tags such as 'controlledAccess', 'motorway',
                           'tunnel' — used by the street-quality metric.
        speed_limit:      Speed limit in km/h for this span, or None if unavailable.
    """

    offset: int
    length: int | None = None
    names: list[dict] = field(default_factory=list)
    street_attributes: list[str] = field(default_factory=list)
    speed_limit: int | None = None


@dataclass
class Action:
    """
    A single turn-by-turn instruction from a HERE route section.

    Attributes:
        action:      Action type string (e.g. 'depart', 'turn', 'arrive').
        duration:    Duration of this action in seconds.
        length:      Distance covered by this action in metres.
        instruction: Human-readable instruction text.
        offset:      Index into the polyline point list where this action starts.
    """

    action: str
    duration: int | None = None
    length: int | None = None
    instruction: str | None = None
    offset: int | None = None


@dataclass
class Candidate:
    """
    One full route candidate returned by the HERE Routing API.

    Attributes:
        polyline: HERE Flexible Polyline encoded geometry string, passed through
                  unmodified (R5.2).
        points:   Decoded list of (lat, lng) tuples — populated by the polyline
                  decoder (task 1.3). Empty until decoded.
        summary:  Route summary (duration, length).
        spans:    List of polyline spans with road attributes.
        actions:  List of turn-by-turn instructions.
        elevation_data: Elevation values in metres per polyline point, or None
                        if elevation data was not available from the API.
    """

    polyline: str
    points: list[tuple[float, float]]
    summary: RouteSummary
    spans: list[Span]
    actions: list[Action]
    elevation_data: list[float] | None = None


# ---------------------------------------------------------------------------
# Scored candidate (output of RouteScorer)
# ---------------------------------------------------------------------------

@dataclass
class ScoredCandidate:
    """
    A route candidate annotated with per-axis scores, a weighted total, and
    a list of axes that fell back to the neutral 0.5 value.

    Attributes:
        candidate: The original Candidate that was scored.
        scores:    Dict with keys 'curvature', 'elevation', 'nature',
                   'street_quality', and 'total'. Each value is in [0, 1].
        degraded:  List of axis names (e.g. 'elevation', 'nature') that used
                   the neutral 0.5 fallback because external data was unavailable.

    Requirements: R3.2
    Design reference: Components and Interfaces / Interface sketch
    """

    candidate: "Candidate"
    scores: dict[str, float]
    degraded: list[str]


# ---------------------------------------------------------------------------
# Land-use / nature-proximity result
# ---------------------------------------------------------------------------

@dataclass
class LandUseResult:
    """
    Result of a HERE Browse/POI proximity query for nature features.

    Attributes:
        items:        Raw POI items returned by the HERE Browse API.
                      Each item is a dict with at minimum a ``distance`` field
                      (metres from the query point).
        is_available: True when the call succeeded; False when it timed out or
                      failed (sentinel / neutral-fallback case).

    The sentinel value (``is_available=False``, ``items=[]``) signals that the
    nature-proximity metric should fall back to 0.5 (R3.4).  The reshaping loop
    is never aborted by a land-use failure.
    """

    items: list[dict]
    is_available: bool

    @classmethod
    def unavailable(cls) -> "LandUseResult":
        """Return the sentinel that triggers the neutral 0.5 fallback (R3.4)."""
        return cls(items=[], is_available=False)


# ---------------------------------------------------------------------------
# Typed exceptions
# ---------------------------------------------------------------------------

class EmptyIntentError(Exception):
    """
    Raised when the user provides an empty or whitespace-only intent string.

    This error is raised *before* any LLM call is made, ensuring no resources
    are consumed for clearly invalid input.

    Requirements: R1.3
    """

    def __init__(self, message: str = "A qualitative intent description is required; input must not be empty or whitespace-only.") -> None:
        super().__init__(message)
        self.message = message


class HereRouteError(Exception):
    """
    Raised by HereClient.route() on any error or timeout.

    Attributes:
        message:     Human-readable description of the failure.
        status_code: HTTP status code from the HERE API, if available.
        cause:       The underlying exception that triggered this error, if any.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.cause = cause

    def __repr__(self) -> str:
        parts = [f"HereRouteError({self.message!r}"]
        if self.status_code is not None:
            parts.append(f", status_code={self.status_code}")
        if self.cause is not None:
            parts.append(f", cause={self.cause!r}")
        return "".join(parts) + ")"


# ---------------------------------------------------------------------------
# Vehicle telemetry (optional request block)
# ---------------------------------------------------------------------------

@dataclass
class VehicleTelemetry:
    """
    Optional telemetry block from the vehicle, supplied in the request.

    Attributes:
        engine_temp_c:  Current engine temperature in °C.
        tire_temp_c:    Current tire temperature in °C.
        ambient_temp_c: Ambient (outside) temperature in °C, optional.

    Requirements: R2.1, R2.3
    Design reference: Data Models / Added to the request
    """

    engine_temp_c: float
    tire_temp_c: float
    ambient_temp_c: Optional[float] = None


# ---------------------------------------------------------------------------
# Advisory models (response additions)
# ---------------------------------------------------------------------------

@dataclass
class Segment:
    """
    Describes a portion of the route affected by an advisory.

    Attributes:
        start_offset_m: Start offset along the route in metres.
        end_offset_m:   End offset along the route in metres.
    """

    start_offset_m: float
    end_offset_m: float


@dataclass
class Advisory:
    """
    A single advisory (weather or cold) included in the response.

    Attributes:
        type:             Advisory type — 'weather' or 'cold'.
        severity:         Severity level — 'info', 'caution', or 'warning'.
        message:          Human-readable description of the advisory.
        affected_segment: Optional segment of the route affected.

    Requirements: R3.1
    Design reference: Components and Interfaces / Interface sketch
    """

    type: Literal["weather", "cold"]
    severity: Literal["info", "caution", "warning"]
    message: str
    affected_segment: Optional[Segment] = None


@dataclass
class Waypoint:
    """
    A warm-up waypoint annotation on the route.

    Attributes:
        lat:      Latitude of the waypoint.
        lng:      Longitude of the waypoint.
        offset_m: Distance along the route in metres.
        eta_s:    Estimated time to reach this point in seconds.

    Requirements: R4.2
    Design reference: Data Models / Added to the response
    """

    lat: float
    lng: float
    offset_m: float
    eta_s: float


@dataclass
class AdvisoryResult:
    """
    Aggregated result of all advisory checks for a route.

    Attributes:
        advisories:      List of Advisory objects (may be empty).
        weather_checked: True if weather check ran successfully; False if
                         skipped or failed.
        thermal_checked: True if thermal check ran successfully; False if
                         skipped or failed (e.g. no telemetry supplied).
        warmup_waypoint: Optional warm-up waypoint (stretch capability).

    Requirements: R3.1, R3.2, R3.3
    Design reference: Components and Interfaces / Interface sketch
    """

    advisories: list[Advisory] = field(default_factory=list)
    weather_checked: bool = False
    thermal_checked: bool = False
    warmup_waypoint: Optional[Waypoint] = None
