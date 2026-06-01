"""
Unit tests for HereClient.route()

Validates:
  - Generation mode sends alternatives=6 and no via (R2.1)
  - Reshaping mode sends via params and returns exactly 1 candidate (R2.1)
  - HereRouteError is raised on HTTP error responses (R2.3)
  - HereRouteError is raised on timeout (R2.3, R4.6)
  - Response parsing produces correct Candidate objects (R2.2)
  - Empty routes list raises HereRouteError

Requirements: R2.1, R2.2, R2.3, R4.6
Design reference: Components and Interfaces / HERE integration
"""

from __future__ import annotations

import asyncio
import sys
import os

import pytest
import pytest_asyncio

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flexpolyline

from here_client import HereClient
from models import Action, Candidate, HereRouteError, RouteSummary, Span
from polyline_decoder import decode


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

ORIGIN = "52.5308,13.3847"
DEST = "48.1351,11.5820"
VIA_1 = "50.1109,8.6821"
VIA_2 = "49.4521,11.0767"

# Two contiguous route sections that share a junction point at (50.1109, 8.6821)
# — the shape HERE returns when a via waypoint splits a route into legs. Used by
# the multi-section tests, where the polyline must actually be decodable.
_SECTION_A_POINTS = [(52.5308, 13.3847), (51.3000, 11.0000), (50.1109, 8.6821)]
_SECTION_B_POINTS = [(50.1109, 8.6821), (49.0000, 10.0000), (48.1351, 11.5820)]
SECTION_A_POLYLINE = flexpolyline.encode(_SECTION_A_POINTS)
SECTION_B_POLYLINE = flexpolyline.encode(_SECTION_B_POINTS)


def _make_section(
    polyline: str = "BFoz5xJ67i1B1B7PzIhaxL",
    duration: int = 3600,
    length: int = 100000,
    spans: list[dict] | None = None,
    actions: list[dict] | None = None,
) -> dict:
    """Build a minimal HERE section dict."""
    return {
        "id": "section-1",
        "type": "vehicle",
        "polyline": polyline,
        "summary": {
            "duration": duration,
            "length": length,
            "baseDuration": duration,
        },
        "spans": spans or [
            {
                "offset": 0,
                "length": 50000,
                "names": [{"value": "Autobahn A9", "language": "de"}],
                "streetAttributes": ["motorway", "controlledAccess"],
            }
        ],
        "actions": actions or [
            {
                "action": "depart",
                "duration": 0,
                "length": 0,
                "instruction": "Head south",
                "offset": 0,
            },
            {
                "action": "arrive",
                "duration": 0,
                "length": 0,
                "instruction": "Arrive at destination",
                "offset": 10,
            },
        ],
    }


def _make_route(polyline: str = "BFoz5xJ67i1B1B7PzIhaxL") -> dict:
    """Build a minimal HERE route dict with one section."""
    return {
        "id": "route-1",
        "sections": [_make_section(polyline=polyline)],
    }


def _make_routes_response(n: int = 1) -> dict:
    """Build a HERE /v8/routes response with n routes."""
    polylines = [
        "BFoz5xJ67i1B1B7PzIhaxL",
        "BFoz5xJ67i1B1B7PzIhaxM",
        "BFoz5xJ67i1B1B7PzIhaxN",
        "BFoz5xJ67i1B1B7PzIhaxO",
        "BFoz5xJ67i1B1B7PzIhaxP",
        "BFoz5xJ67i1B1B7PzIhaxQ",
    ]
    return {
        "routes": [_make_route(polylines[i % len(polylines)]) for i in range(n)]
    }


# ---------------------------------------------------------------------------
# Generation mode tests
# ---------------------------------------------------------------------------

class TestGenerationMode:
    """Tests for the generation pass (alternatives=6, no via)."""

    @pytest.mark.asyncio
    async def test_generation_sends_alternatives_6(self):
        """Generation mode must send alternatives=6 in the request params."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, alternatives=6)

        assert captured_params.get("alternatives") == 6

    @pytest.mark.asyncio
    async def test_generation_sends_no_via(self):
        """Generation mode must not include via in the request params."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, alternatives=6)

        assert "via" not in captured_params

    @pytest.mark.asyncio
    async def test_generation_sends_required_return_fields(self):
        """Generation mode must always request return=polyline,elevation,summary,actions."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, alternatives=6)

        assert captured_params.get("return") == "polyline,elevation,summary,actions"

    @pytest.mark.asyncio
    async def test_generation_sends_required_spans_fields(self):
        """Generation mode must always request spans=streetAttributes,names,length,speedLimit."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, alternatives=6)

        assert captured_params.get("spans") == "streetAttributes,names,length,speedLimit"

    @pytest.mark.asyncio
    async def test_generation_returns_multiple_candidates(self):
        """Generation mode returns all candidates from the HERE response (up to 6)."""
        async def mock_callable(params: dict) -> dict:
            return _make_routes_response(n=6)

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert len(candidates) == 6

    @pytest.mark.asyncio
    async def test_generation_returns_candidate_objects(self):
        """Generation mode returns Candidate instances with correct fields."""
        async def mock_callable(params: dict) -> dict:
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert len(candidates) == 1
        c = candidates[0]
        assert isinstance(c, Candidate)
        assert isinstance(c.polyline, str)
        assert len(c.polyline) > 0
        assert isinstance(c.summary, RouteSummary)
        assert isinstance(c.spans, list)
        assert isinstance(c.actions, list)

    @pytest.mark.asyncio
    async def test_generation_parses_summary_correctly(self):
        """Generation mode correctly parses duration and length from the response."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(duration=7200, length=250000)
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert candidates[0].summary.duration_s == 7200
        assert candidates[0].summary.length_m == 250000

    @pytest.mark.asyncio
    async def test_generation_parses_spans(self):
        """Generation mode correctly parses span street attributes."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(
                                spans=[
                                    {
                                        "offset": 0,
                                        "length": 10000,
                                        "names": [{"value": "B500", "language": "de"}],
                                        "streetAttributes": ["tunnel"],
                                    }
                                ]
                            )
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert len(candidates[0].spans) == 1
        span = candidates[0].spans[0]
        assert isinstance(span, Span)
        assert "tunnel" in span.street_attributes
        assert span.names[0]["value"] == "B500"

    @pytest.mark.asyncio
    async def test_generation_parses_actions(self):
        """Generation mode correctly parses turn-by-turn actions."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(
                                actions=[
                                    {
                                        "action": "turn",
                                        "duration": 30,
                                        "length": 500,
                                        "instruction": "Turn left onto B500",
                                        "offset": 5,
                                    }
                                ]
                            )
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert len(candidates[0].actions) == 1
        action = candidates[0].actions[0]
        assert isinstance(action, Action)
        assert action.action == "turn"
        assert action.instruction == "Turn left onto B500"

    @pytest.mark.asyncio
    async def test_generation_polyline_passed_through_unmodified(self):
        """The polyline string must be byte-identical to what HERE returned (R5.2)."""
        expected_polyline = "BFoz5xJ67i1B1B7PzIhaxL_UNIQUE_MARKER"

        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [_make_section(polyline=expected_polyline)],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert candidates[0].polyline == expected_polyline

    @pytest.mark.asyncio
    async def test_generation_without_alternatives_param(self):
        """Calling route() with alternatives=0 (default) omits the param."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST)

        assert "alternatives" not in captured_params


# ---------------------------------------------------------------------------
# Reshaping mode tests
# ---------------------------------------------------------------------------

class TestReshapingMode:
    """Tests for the reshaping pass (via provided, single candidate returned)."""

    @pytest.mark.asyncio
    async def test_reshaping_sends_via_params(self):
        """Reshaping mode must include via in the request params."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, via=[VIA_1])

        assert "via" in captured_params
        assert captured_params["via"] == [VIA_1]

    @pytest.mark.asyncio
    async def test_reshaping_sends_multiple_via_params(self):
        """Reshaping mode correctly passes multiple via waypoints."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, via=[VIA_1, VIA_2])

        assert captured_params["via"] == [VIA_1, VIA_2]

    @pytest.mark.asyncio
    async def test_reshaping_does_not_send_alternatives(self):
        """Reshaping mode must NOT send alternatives (HERE v8 constraint)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, via=[VIA_1])

        assert "alternatives" not in captured_params

    @pytest.mark.asyncio
    async def test_reshaping_returns_exactly_one_candidate(self):
        """Reshaping mode returns exactly 1 candidate (HERE v8 returns 1 with via)."""
        async def mock_callable(params: dict) -> dict:
            # HERE returns exactly 1 route when via is present
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, via=[VIA_1])

        assert len(candidates) == 1

    @pytest.mark.asyncio
    async def test_reshaping_sends_required_return_fields(self):
        """Reshaping mode must always request return=polyline,elevation,summary,actions."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, via=[VIA_1])

        assert captured_params.get("return") == "polyline,elevation,summary,actions"

    @pytest.mark.asyncio
    async def test_reshaping_sends_required_spans_fields(self):
        """Reshaping mode must always request spans=streetAttributes,names,length,speedLimit."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_routes_response(n=1)

        client = HereClient(route_callable=mock_callable)
        await client.route(ORIGIN, DEST, via=[VIA_1])

        assert captured_params.get("spans") == "streetAttributes,names,length,speedLimit"


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------

class TestErrorHandling:
    """Tests for HereRouteError on HTTP errors and timeouts (R2.3, R4.6)."""

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_http_error(self):
        """HereRouteError is raised when the callable raises HereRouteError."""
        async def mock_callable(params: dict) -> dict:
            raise HereRouteError("HTTP 401 Unauthorized", status_code=401)

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_generic_exception(self):
        """HereRouteError is raised when the callable raises any other exception."""
        async def mock_callable(params: dict) -> dict:
            raise ConnectionError("Network unreachable")

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert "Network unreachable" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_timeout(self):
        """HereRouteError is raised when the call exceeds the timeout."""
        async def mock_callable(params: dict) -> dict:
            # Simulate a call that never returns
            await asyncio.sleep(60)
            return _make_routes_response(n=1)

        # Use a very short timeout so the test runs quickly
        client = HereClient(route_callable=mock_callable, timeout_s=1)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert "timed out" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_empty_routes(self):
        """HereRouteError is raised when the response contains no routes."""
        async def mock_callable(params: dict) -> dict:
            return {"routes": []}

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert "no routes" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_missing_polyline(self):
        """HereRouteError is raised when a route section has no polyline."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            {
                                "id": "s1",
                                "type": "vehicle",
                                # polyline intentionally omitted
                                "summary": {"duration": 3600, "length": 100000},
                                "spans": [],
                                "actions": [],
                            }
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError):
            await client.route(ORIGIN, DEST, alternatives=6)

    @pytest.mark.asyncio
    async def test_raises_here_route_error_on_route_with_no_sections(self):
        """HereRouteError is raised when a route has no sections."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError):
            await client.route(ORIGIN, DEST, alternatives=6)

    @pytest.mark.asyncio
    async def test_here_route_error_preserves_status_code(self):
        """HereRouteError carries the HTTP status code when available."""
        async def mock_callable(params: dict) -> dict:
            raise HereRouteError("Rate limit exceeded", status_code=429)

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert exc_info.value.status_code == 429

    @pytest.mark.asyncio
    async def test_here_route_error_preserves_cause(self):
        """HereRouteError preserves the underlying exception as cause."""
        original_exc = ConnectionError("DNS resolution failed")

        async def mock_callable(params: dict) -> dict:
            raise original_exc

        client = HereClient(route_callable=mock_callable)

        with pytest.raises(HereRouteError) as exc_info:
            await client.route(ORIGIN, DEST, alternatives=6)

        assert exc_info.value.cause is original_exc


# ---------------------------------------------------------------------------
# Multi-section route tests
# ---------------------------------------------------------------------------

class TestMultiSectionRoutes:
    """Tests for routes with multiple sections (aggregation behavior)."""

    @pytest.mark.asyncio
    async def test_multi_section_aggregates_summary(self):
        """Duration and length are summed across all sections."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(
                                polyline=SECTION_A_POLYLINE,
                                duration=1800,
                                length=50000,
                            ),
                            _make_section(
                                polyline=SECTION_B_POLYLINE,
                                duration=1800,
                                length=50000,
                            ),
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert candidates[0].summary.duration_s == 3600
        assert candidates[0].summary.length_m == 100000

    @pytest.mark.asyncio
    async def test_multi_section_joins_all_section_polylines(self):
        """The Candidate polyline spans every section, not just the first.

        Regression for the customer-frontend bug where multi-section routes
        (e.g. when a via waypoint is injected) only rendered the first leg.
        """
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(polyline=SECTION_A_POLYLINE),
                            _make_section(polyline=SECTION_B_POLYLINE),
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        points = decode(candidates[0].polyline)

        # Both sections' geometry is present, with the shared junction de-duped:
        # 3 + 3 points minus 1 duplicate junction = 5.
        assert len(points) == 5
        # Starts at section A's origin and ends at section B's destination.
        assert points[0] == pytest.approx(_SECTION_A_POINTS[0])
        assert points[-1] == pytest.approx(_SECTION_B_POINTS[-1])
        # The destination of the full route would be missing under the old
        # first-section-only behavior.
        assert points[-1] != pytest.approx(_SECTION_A_POINTS[-1])

    @pytest.mark.asyncio
    async def test_single_section_polyline_passed_through_unchanged(self):
        """Single-section routes keep the polyline byte-for-byte (R5.2)."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [_make_section(polyline=SECTION_A_POLYLINE)],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert candidates[0].polyline == SECTION_A_POLYLINE

    @pytest.mark.asyncio
    async def test_multi_section_concatenates_spans_and_actions(self):
        """Spans and actions from all sections are concatenated."""
        async def mock_callable(params: dict) -> dict:
            return {
                "routes": [
                    {
                        "id": "r1",
                        "sections": [
                            _make_section(
                                polyline=SECTION_A_POLYLINE,
                                spans=[{"offset": 0, "length": 1000, "names": [], "streetAttributes": []}],
                                actions=[{"action": "depart", "duration": 0, "length": 0, "instruction": "Go", "offset": 0}],
                            ),
                            _make_section(
                                polyline=SECTION_B_POLYLINE,
                                spans=[{"offset": 5, "length": 2000, "names": [], "streetAttributes": ["motorway"]}],
                                actions=[{"action": "arrive", "duration": 0, "length": 0, "instruction": "Arrive", "offset": 10}],
                            ),
                        ],
                    }
                ]
            }

        client = HereClient(route_callable=mock_callable)
        candidates = await client.route(ORIGIN, DEST, alternatives=6)

        assert len(candidates[0].spans) == 2
        assert len(candidates[0].actions) == 2


# ---------------------------------------------------------------------------
# HereRouteError model tests
# ---------------------------------------------------------------------------

class TestHereRouteErrorModel:
    """Tests for the HereRouteError exception class."""

    def test_here_route_error_is_exception(self):
        """HereRouteError must be a subclass of Exception."""
        err = HereRouteError("test error")
        assert isinstance(err, Exception)

    def test_here_route_error_message(self):
        """HereRouteError stores the message."""
        err = HereRouteError("something went wrong")
        assert err.message == "something went wrong"
        assert str(err) == "something went wrong"

    def test_here_route_error_optional_status_code(self):
        """HereRouteError status_code defaults to None."""
        err = HereRouteError("error")
        assert err.status_code is None

    def test_here_route_error_with_status_code(self):
        """HereRouteError stores the HTTP status code."""
        err = HereRouteError("not found", status_code=404)
        assert err.status_code == 404

    def test_here_route_error_with_cause(self):
        """HereRouteError stores the underlying cause exception."""
        cause = TimeoutError("timed out")
        err = HereRouteError("timeout", cause=cause)
        assert err.cause is cause
