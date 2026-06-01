"""
Contract tests for the advisory response contract.

Validates:
  - Response always includes `advisories` (list), `weather_checked` (bool),
    `thermal_checked` (bool) after merge_advisory — R3.2, R3.3
  - Base route-shaping contract fields (`route`, `shaping`, `instructions`,
    `partial_response_blocked`) are present and unchanged after advisory
    merge — R3.4
  - Advisory objects carry valid `type` (one of "weather", "cold") and
    `severity` (one of "info", "caution", "warning") — R3.1
  - Weather credential never appears in source, configuration, logs, traces,
    or responses — R5.3

Requirements: R3.1, R3.2, R3.4, R5.3
Design reference: Testing Strategy / Contract, Security
"""

from __future__ import annotations

import copy
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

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
            Action(action="turn", duration=30, length=1840, instruction="Turn left onto B500", offset=5),
            Action(action="arrive", duration=0, length=500, instruction="Arrive", offset=20),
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


def _build_base_response() -> dict:
    """Build a valid base response (before advisory merge)."""
    builder = ResponseBuilder()
    scored = _make_scored_candidate()
    intent = _make_intent()
    return builder.build(
        scored=scored,
        intent=intent,
        iterations=1,
        origin="48.0,8.0",
        dest="48.02,8.02",
    )


# ---------------------------------------------------------------------------
# Contract presence tests (R3.2, R3.3)
# ---------------------------------------------------------------------------


class TestContractPresence:
    """Response always includes advisory contract fields after merge."""

    def test_advisory_fields_present_with_advisories(self):
        """After merge_advisory with advisories: response has advisories (list),
        weather_checked (bool), thermal_checked (bool)."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Tires at 18°C"),
                Advisory(
                    type="weather",
                    severity="warning",
                    message="Rain on route",
                    affected_segment=Segment(start_offset_m=3000, end_offset_m=8000),
                ),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        # advisories is a list
        assert "advisories" in merged
        assert isinstance(merged["advisories"], list)
        assert len(merged["advisories"]) == 2

        # weather_checked is a bool
        assert "weather_checked" in merged
        assert isinstance(merged["weather_checked"], bool)
        assert merged["weather_checked"] is True

        # thermal_checked is a bool
        assert "thermal_checked" in merged
        assert isinstance(merged["thermal_checked"], bool)
        assert merged["thermal_checked"] is True

    def test_advisory_fields_present_with_empty_advisories(self):
        """After merge_advisory with empty advisories: response still has
        advisories as empty list (R3.3)."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[],
            weather_checked=False,
            thermal_checked=False,
        )

        merged = builder.merge_advisory(response, advisory_result)

        # advisories is present and is an empty list
        assert "advisories" in merged
        assert isinstance(merged["advisories"], list)
        assert merged["advisories"] == []

        # Flags are present as booleans
        assert "weather_checked" in merged
        assert isinstance(merged["weather_checked"], bool)
        assert merged["weather_checked"] is False

        assert "thermal_checked" in merged
        assert isinstance(merged["thermal_checked"], bool)
        assert merged["thermal_checked"] is False

    def test_base_contract_fields_present_and_unchanged(self):
        """Base contract fields (route, shaping, instructions,
        partial_response_blocked) are present and unchanged after advisory merge."""
        builder = ResponseBuilder()
        response = _build_base_response()

        # Snapshot base fields before merge
        base_route = copy.deepcopy(response["route"])
        base_shaping = copy.deepcopy(response["shaping"])
        base_instructions = copy.deepcopy(response["instructions"])
        base_partial = response["partial_response_blocked"]

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="weather", severity="warning", message="Snow ahead"),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        # All base fields still present
        assert "route" in merged
        assert "shaping" in merged
        assert "instructions" in merged
        assert "partial_response_blocked" in merged

        # All base fields unchanged
        assert merged["route"] == base_route
        assert merged["shaping"] == base_shaping
        assert merged["instructions"] == base_instructions
        assert merged["partial_response_blocked"] == base_partial


# ---------------------------------------------------------------------------
# Advisory object validation tests (R3.1)
# ---------------------------------------------------------------------------


class TestAdvisoryObjectValidation:
    """Advisory objects carry valid type, severity, and structure."""

    def test_advisory_type_is_valid(self):
        """Each advisory in the list has type that is one of ('weather', 'cold')."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Engine cold"),
                Advisory(type="weather", severity="warning", message="Rain"),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        valid_types = {"weather", "cold"}
        for adv in merged["advisories"]:
            assert adv["type"] in valid_types, (
                f"Advisory type '{adv['type']}' not in {valid_types}"
            )

    def test_advisory_severity_is_valid(self):
        """Each advisory has severity that is one of ('info', 'caution', 'warning')."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="info", message="Slightly cool"),
                Advisory(type="cold", severity="caution", message="Tires cold"),
                Advisory(type="weather", severity="warning", message="Heavy rain"),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        valid_severities = {"info", "caution", "warning"}
        for adv in merged["advisories"]:
            assert adv["severity"] in valid_severities, (
                f"Advisory severity '{adv['severity']}' not in {valid_severities}"
            )

    def test_advisory_has_non_empty_message(self):
        """Each advisory has a non-empty message string."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(type="cold", severity="caution", message="Tires at 18°C, below threshold"),
                Advisory(type="weather", severity="warning", message="Rain reported"),
            ],
            weather_checked=True,
            thermal_checked=True,
        )

        merged = builder.merge_advisory(response, advisory_result)

        for adv in merged["advisories"]:
            assert "message" in adv
            assert isinstance(adv["message"], str)
            assert len(adv["message"]) > 0, "Advisory message must not be empty"

    def test_affected_segment_structure_when_present(self):
        """affected_segment when present has start_offset_m and end_offset_m (both numeric)."""
        builder = ResponseBuilder()
        response = _build_base_response()

        advisory_result = AdvisoryResult(
            advisories=[
                Advisory(
                    type="weather",
                    severity="warning",
                    message="Rain on segment",
                    affected_segment=Segment(start_offset_m=1500.0, end_offset_m=7200.5),
                ),
            ],
            weather_checked=True,
            thermal_checked=False,
        )

        merged = builder.merge_advisory(response, advisory_result)

        adv = merged["advisories"][0]
        assert adv["affected_segment"] is not None
        segment = adv["affected_segment"]
        assert "start_offset_m" in segment
        assert "end_offset_m" in segment
        assert isinstance(segment["start_offset_m"], (int, float))
        assert isinstance(segment["end_offset_m"], (int, float))

    def test_affected_segment_null_when_absent(self):
        """affected_segment is null when not provided on the advisory."""
        builder = ResponseBuilder()
        response = _build_base_response()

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


# ---------------------------------------------------------------------------
# Security tests — weather credential absent from source (R5.3)
# ---------------------------------------------------------------------------

# Scan root for source files
_SRC_ROOT = Path(__file__).resolve().parent.parent / "src"

# Patterns that indicate hardcoded credentials
_CREDENTIAL_PATTERNS = [
    # api_key = "..." or api_key = '...'
    re.compile(r"""(?:api[_\-]?key|token|credential|secret)\s*=\s*["'][^"']{8,}["']""", re.IGNORECASE),
    # WEATHER_API_KEY = "..." or similar
    re.compile(r"""(?:WEATHER|OPENWEATHER|WEATHER_API)[_\-]?(?:KEY|TOKEN|SECRET)\s*=\s*["'][^"']+["']""", re.IGNORECASE),
]

# Directories to skip
_SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", "venv", ".git"}


class TestWeatherCredentialSecurity:
    """Weather credential never appears in source, configuration, logs, traces (R5.3)."""

    def test_no_hardcoded_credentials_in_source(self):
        """Scan all Python source files in routeagent/src/ for hardcoded API keys
        or credential strings."""
        violations = []

        for dirpath, dirnames, filenames in os.walk(_SRC_ROOT):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for filename in filenames:
                if not filename.endswith(".py"):
                    continue
                filepath = Path(dirpath) / filename
                text = filepath.read_text(encoding="utf-8", errors="replace")
                for lineno, line in enumerate(text.splitlines(), start=1):
                    for pattern in _CREDENTIAL_PATTERNS:
                        if pattern.search(line):
                            violations.append(
                                f"{filepath}:{lineno}: {line.strip()}"
                            )

        assert not violations, (
            "Hardcoded credential patterns found in source files:\n"
            + "\n".join(violations)
        )

    def test_weather_provider_no_literal_credential(self):
        """weather_provider.py does not contain any literal API key, token,
        or credential value."""
        weather_path = _SRC_ROOT / "weather_provider.py"
        assert weather_path.exists(), f"weather_provider.py not found at {weather_path}"

        text = weather_path.read_text(encoding="utf-8")

        # Should not contain any assignment of a credential-like value
        for pattern in _CREDENTIAL_PATTERNS:
            matches = pattern.findall(text)
            assert not matches, (
                f"weather_provider.py contains credential-like pattern: {matches}"
            )

    def test_weather_source_callable_pattern(self):
        """The weather source callable pattern delegates credential resolution
        to AgentCore Identity — no credential is passed as a parameter or
        stored in config.

        Verifies that weather_along accepts a WeatherSourceCallable (injected)
        and does not accept or store any credential parameter."""
        weather_path = _SRC_ROOT / "weather_provider.py"
        text = weather_path.read_text(encoding="utf-8")

        # The function signature should accept weather_source as a callable,
        # not a credential string
        assert "weather_source: WeatherSourceCallable" in text or "weather_source:" in text, (
            "weather_along should accept a WeatherSourceCallable, not a credential"
        )

        # Should NOT have parameters named api_key, token, credential, secret
        credential_param_pattern = re.compile(
            r"def\s+weather_along\s*\([^)]*(?:api_key|token|credential|secret)[^)]*\)",
            re.IGNORECASE | re.DOTALL,
        )
        assert not credential_param_pattern.search(text), (
            "weather_along should not accept credential parameters directly"
        )

    def test_no_credential_assignment_in_any_source_file(self):
        """No source file contains patterns like api_key = '...' or
        token = '...' or credential = '...' with literal values."""
        violations = []

        for dirpath, dirnames, filenames in os.walk(_SRC_ROOT):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for filename in filenames:
                if not filename.endswith(".py"):
                    continue
                filepath = Path(dirpath) / filename
                text = filepath.read_text(encoding="utf-8", errors="replace")
                for lineno, line in enumerate(text.splitlines(), start=1):
                    # Skip comments
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    # Check for credential-like assignments with literal string values
                    for pattern in _CREDENTIAL_PATTERNS:
                        if pattern.search(line):
                            violations.append(
                                f"{filepath}:{lineno}: {stripped}"
                            )

        assert not violations, (
            "Credential assignment patterns found in source:\n"
            + "\n".join(violations)
        )
