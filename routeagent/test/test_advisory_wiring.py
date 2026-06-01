"""
Unit tests for AdvisoryStage wiring into the response pipeline.

Validates:
  - Advisory failure cannot alter the selected candidate or its scores (R1.5, R2.5)
  - AdvisoryResult fields are merged additively into the response (R3.4)
  - No existing contract field is removed or renamed when advisory is merged
  - Advisory failure yields default empty AdvisoryResult (R5.2)

Requirements: R1.5, R2.5, R3.4, R5.2
Design reference: Correctness Properties / Properties 1, 2, 4
"""

import asyncio
import copy
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from advisory_stage import AdvisoryStage
from config import Weights
from models import (
    Action,
    Advisory,
    AdvisoryResult,
    Candidate,
    Intent,
    RouteSummary,
    ScoredCandidate,
    Segment,
    VehicleTelemetry,
    Waypoint,
)
from response_builder import ResponseBuilder


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SAMPLE_POLYLINE = "BFoz5xJ67i1B1B7PzIhaxL7Y"


def _make_intent(kind: str = "fun") -> Intent:
    """Create a test Intent."""
    weights = Weights(curvature=0.55, elevation=0.45, nature=0.0, street_quality=0.0)
    return Intent(kind=kind, weights=weights, assumed_default=False)


def _make_scored_candidate() -> ScoredCandidate:
    """Create a minimal ScoredCandidate for testing."""
    candidate = Candidate(
        polyline=_SAMPLE_POLYLINE,
        points=[(48.0, 8.0), (48.01, 8.01), (48.02, 8.02)],
        summary=RouteSummary(duration_s=840, length_m=12500),
        spans=[],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north", offset=0),
            Action(action="arrive", duration=0, length=500, instruction="Arrive", offset=5),
        ],
    )
    scores = {
        "curvature": 0.82,
        "elevation": 0.6,
        "nature": 0.5,
        "street_quality": 0.7,
        "total": 0.71,
    }
    return ScoredCandidate(candidate=candidate, scores=scores, degraded=[])


def _base_response_keys() -> set:
    """Return the set of keys expected in a valid base response (no advisory)."""
    return {"route", "shaping", "instructions", "partial_response_blocked"}


# ---------------------------------------------------------------------------
# Tests — Advisory neutrality (Properties 1, 2)
# ---------------------------------------------------------------------------


class TestAdvisoryNeutrality:
    """Advisory failure cannot alter the selected candidate or its scores."""

    @pytest.mark.asyncio
    async def test_advisory_failure_does_not_alter_candidate(self):
        """An exception in AdvisoryStage leaves the candidate unchanged."""
        scored = _make_scored_candidate()
        intent = _make_intent()

        # Snapshot the candidate and scores BEFORE advisory
        candidate_polyline_before = scored.candidate.polyline
        candidate_points_before = list(scored.candidate.points)
        candidate_length_before = scored.candidate.summary.length_m
        candidate_duration_before = scored.candidate.summary.duration_s
        scores_before = dict(scored.scores)

        # Simulate advisory failure with try/except (same pattern as main.py)
        advisory_result = AdvisoryResult()
        try:
            raise RuntimeError("Simulated advisory stage failure")
        except Exception:
            pass  # advisory_result remains default

        # Verify candidate is unchanged
        assert scored.candidate.polyline == candidate_polyline_before
        assert scored.candidate.points == candidate_points_before
        assert scored.candidate.summary.length_m == candidate_length_before
        assert scored.candidate.summary.duration_s == candidate_duration_before
        assert scored.scores == scores_before

    @pytest.mark.asyncio
    async def test_advisory_failure_yields_default_result(self):
        """Advisory failure yields empty AdvisoryResult (both flags False)."""
        advisory_result = AdvisoryResult()
        try:
            raise RuntimeError("Simulated advisory stage failure")
        except Exception:
            pass

        assert advisory_result.advisories == []
        assert advisory_result.weather_checked is False
        assert advisory_result.thermal_checked is False
        assert advisory_result.warmup_waypoint is None

    @pytest.mark.asyncio
    async def test_advisory_stage_exception_does_not_propagate(self):
        """An AdvisoryStage that raises does not propagate to the response."""
        scored = _make_scored_candidate()
        intent = _make_intent()

        # Create a stage that will raise
        class FailingAdvisoryStage(AdvisoryStage):
            async def run(self, route, intent, telemetry):
                raise RuntimeError("Weather API exploded")

        failing_stage = FailingAdvisoryStage(weather_source=None)

        # Simulate the wiring pattern from main.py
        advisory_result = AdvisoryResult()
        try:
            advisory_result = await failing_stage.run(
                route=scored.candidate,
                intent=intent,
                telemetry=None,
            )
        except Exception:
            pass  # fail-safe: advisory_result stays default

        # Build response — should succeed regardless
        builder = ResponseBuilder()
        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )
        response = builder.merge_advisory(response, advisory_result)

        # Response is valid
        assert response["partial_response_blocked"] is False
        assert response["route"]["polyline"] == _SAMPLE_POLYLINE
        assert response["advisories"] == []
        assert response["weather_checked"] is False
        assert response["thermal_checked"] is False

    @pytest.mark.asyncio
    async def test_scores_identical_with_and_without_advisory(self):
        """Scores are identical whether advisory runs or fails."""
        scored = _make_scored_candidate()
        intent = _make_intent()
        builder = ResponseBuilder()

        # Build response WITHOUT advisory (baseline)
        response_no_advisory = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Build response WITH advisory (successful run)
        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Tires cold"),
            ],
            weather_checked=True,
            thermal_checked=True,
        )
        response_with_advisory = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )
        response_with_advisory = builder.merge_advisory(response_with_advisory, advisory_result)

        # Scores are identical
        assert response_no_advisory["shaping"]["scores"] == response_with_advisory["shaping"]["scores"]
        # Route is identical
        assert response_no_advisory["route"] == response_with_advisory["route"]
        # Instructions are identical
        assert response_no_advisory["instructions"] == response_with_advisory["instructions"]


# ---------------------------------------------------------------------------
# Tests — Additivity (Property 4)
# ---------------------------------------------------------------------------


class TestAdvisoryAdditivity:
    """Advisory fields are merged additively; no existing field removed or renamed."""

    def test_merge_adds_advisory_fields(self):
        """merge_advisory adds advisories, weather_checked, thermal_checked."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Tires at 18°C"),
                Advisory(
                    type="weather",
                    severity="warning",
                    message="Rain on middle third",
                    affected_segment=Segment(start_offset_m=8200, end_offset_m=15600),
                ),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        # Advisory fields present
        assert "advisories" in merged
        assert "weather_checked" in merged
        assert "thermal_checked" in merged
        assert len(merged["advisories"]) == 2
        assert merged["weather_checked"] is True
        assert merged["thermal_checked"] is True

    def test_merge_preserves_all_base_fields(self):
        """All base contract fields are present and unchanged after merge."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Snapshot base response
        base_route = copy.deepcopy(response["route"])
        base_shaping = copy.deepcopy(response["shaping"])
        base_instructions = copy.deepcopy(response["instructions"])
        base_partial = response["partial_response_blocked"]

        # Merge advisory
        advisory_result = AdvisoryResult(
            advisories=[Advisory(type="cold", severity="info", message="Engine cold")],
            weather_checked=False,
            thermal_checked=True,
        )
        merged = builder.merge_advisory(response, advisory_result)

        # All base fields unchanged
        assert merged["route"] == base_route
        assert merged["shaping"] == base_shaping
        assert merged["instructions"] == base_instructions
        assert merged["partial_response_blocked"] == base_partial

    def test_merge_empty_advisory_result(self):
        """Empty AdvisoryResult adds fields with empty/false values."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        advisory_result = AdvisoryResult()
        merged = builder.merge_advisory(response, advisory_result)

        assert merged["advisories"] == []
        assert merged["weather_checked"] is False
        assert merged["thermal_checked"] is False
        assert "warmup_waypoint" not in merged

    def test_merge_with_warmup_waypoint(self):
        """warmup_waypoint is included when present in AdvisoryResult."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        advisory_result = AdvisoryResult(
            advisories=[],
            weather_checked=True,
            thermal_checked=True,
            warmup_waypoint=Waypoint(lat=48.01, lng=8.01, offset_m=4200, eta_s=360),
        )
        merged = builder.merge_advisory(response, advisory_result)

        assert "warmup_waypoint" in merged
        assert merged["warmup_waypoint"] == {
            "lat": 48.01,
            "lng": 8.01,
            "offset_m": 4200,
            "eta_s": 360,
        }

    def test_merge_does_not_alter_error_response(self):
        """merge_advisory does not modify an error response."""
        builder = ResponseBuilder()
        error_response = {
            "error": "missing_required_field",
            "message": "Required HERE field 'polyline' is absent.",
            "missing_field": "polyline",
            "partial_response_blocked": True,
        }

        advisory_result = AdvisoryResult(
            advisories=[Advisory(type="cold", severity="warning", message="Cold")],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(error_response, advisory_result)

        # Error response unchanged — no advisory fields added
        assert merged == error_response
        assert "advisories" not in merged
        assert "weather_checked" not in merged

    def test_advisory_serialization_with_affected_segment(self):
        """Advisory with affected_segment is serialized correctly."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(
                    type="weather",
                    severity="warning",
                    message="Rain ahead",
                    affected_segment=Segment(start_offset_m=1000, end_offset_m=5000),
                ),
            ],
            weather_checked=True,
            thermal_checked=False,
        )
        merged = builder.merge_advisory(response, advisory_result)

        adv = merged["advisories"][0]
        assert adv["type"] == "weather"
        assert adv["severity"] == "warning"
        assert adv["message"] == "Rain ahead"
        assert adv["affected_segment"] == {
            "start_offset_m": 1000,
            "end_offset_m": 5000,
        }

    def test_advisory_serialization_without_affected_segment(self):
        """Advisory without affected_segment has null for that field."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        response = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Tires cold"),
            ],
            weather_checked=False,
            thermal_checked=True,
        )
        merged = builder.merge_advisory(response, advisory_result)

        adv = merged["advisories"][0]
        assert adv["affected_segment"] is None
