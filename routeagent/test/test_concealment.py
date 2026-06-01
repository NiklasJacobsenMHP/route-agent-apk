"""
Concealment property-based tests — fuzz driver-facing outputs.

**Validates: Requirements 2.3, 3.1**

Property 4 (Terminology concealment): every driver-facing string passes the
banned-term lint; a failing lint blocks the response.

Property 5 (Detour concealment): the numeric detour budget never appears in
any driver-facing string; only DetourMapper sees it.

Testing strategy:
- Use hypothesis to generate a variety of BridgeResult inputs and mock LLM
  responses.
- For each generated output, assert lint_banned_terms returns empty.
- Assert no numeric detour budget value (0.10, 0.25, 0.60, 1.10, 1.25, 1.60,
  or DETOUR_BUDGET) appears in any driver-facing string.

Requirements: R2.3, R3.1
Design reference: Correctness Properties / Properties 4, 5
"""

import sys
import os

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import DETOUR_BUDGET
from conversation.response_phraser import (
    BANNED_TERMS,
    ResponsePhraser,
    lint_banned_terms,
)
from conversation.routing_bridge import BridgeResult
from models import Advisory, Candidate, RouteSummary, ScoredCandidate


# ---------------------------------------------------------------------------
# Numeric values that must NEVER appear in driver-facing strings (R2.3)
# ---------------------------------------------------------------------------

# Fractional detour budgets from DetourMapper
_DETOUR_FRACTIONS = [0.10, 0.25, 0.60]

# Multiplier forms (1.0 + fraction) used by RoutingBridge._resolve_detour
_DETOUR_MULTIPLIERS = [1.10, 1.25, 1.60]

# The global DETOUR_BUDGET constant
_ALL_BANNED_NUMERICS = _DETOUR_FRACTIONS + _DETOUR_MULTIPLIERS + [DETOUR_BUDGET]

# String representations to check for in outputs
_BANNED_NUMERIC_STRINGS = [f"{v:.2f}" for v in _ALL_BANNED_NUMERICS] + [
    f"{v}" for v in _ALL_BANNED_NUMERICS
]
# Deduplicate
_BANNED_NUMERIC_STRINGS = list(set(_BANNED_NUMERIC_STRINGS))


# ---------------------------------------------------------------------------
# Strategies for hypothesis
# ---------------------------------------------------------------------------

# Clean LLM responses that a well-behaved model would produce
_CLEAN_RESPONSES = st.sampled_from([
    "I found a winding road through the hills, about ten minutes longer.",
    "Here's a quick highway route that gets you there in 20 minutes.",
    "This route takes you along the coast with some beautiful views.",
    "A straightforward drive through town, about 15 minutes.",
    "I've got a fun route with plenty of curves and elevation changes.",
    "This path goes through a quiet residential area before hitting the main road.",
    "You'll pass through rolling countryside on this one.",
    "A direct route along the river, nice and smooth.",
    "This takes you over the bridge and through the park area.",
    "A slightly longer way around but with much less traffic.",
    "The fastest option today — straight down the motorway.",
    "A scenic drive through the valley, about 25 minutes total.",
    "This route avoids the construction zone and adds just five minutes.",
    "You'll wind through some charming villages on this path.",
    "A peaceful drive with gentle turns and open views.",
])

# Advisory messages that are realistic and clean
_ADVISORY_MESSAGES = st.sampled_from([
    "Rain expected along the northern section.",
    "Light fog reducing visibility in the valley.",
    "Tires may need a few minutes to warm up.",
    "Engine temperature is low; consider gentle driving initially.",
    "Heavy rain forecast for the next hour.",
    "Wind gusts expected on exposed sections.",
    "Road surface may be slippery due to recent rain.",
    "Temperature dropping below freezing on higher sections.",
    "Snow flurries possible along the mountain pass.",
    "Clear conditions expected for the entire route.",
])

_ADVISORY_TYPES = st.sampled_from(["weather", "cold"])
_ADVISORY_SEVERITIES = st.sampled_from(["info", "caution", "warning"])

_SCORES = st.fixed_dictionaries({
    "total": st.floats(min_value=0.0, max_value=1.0),
    "curvature": st.floats(min_value=0.0, max_value=1.0),
    "elevation": st.floats(min_value=0.0, max_value=1.0),
})

_DURATIONS = st.integers(min_value=60, max_value=7200)
_DISTANCES = st.integers(min_value=500, max_value=200000)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_advisory(adv_type: str, severity: str, message: str) -> Advisory:
    """Create an Advisory instance."""
    return Advisory(type=adv_type, severity=severity, message=message)


def _make_bridge_result(
    duration_s: int,
    length_m: int,
    scores: dict,
    advisories: list[Advisory],
) -> BridgeResult:
    """Create a successful BridgeResult for testing."""
    candidate = Candidate(
        polyline="encoded_data",
        points=[(52.5, 13.4), (52.6, 13.5)],
        summary=RouteSummary(duration_s=duration_s, length_m=length_m),
        spans=[],
        actions=[],
    )
    scored = ScoredCandidate(
        candidate=candidate,
        scores=scores,
        degraded=[],
    )
    return BridgeResult(
        success=True,
        route=scored,
        scores=scored.scores,
        advisories=advisories,
    )


def _assert_no_banned_numerics(text: str) -> None:
    """Assert that no banned numeric detour value appears in the text."""
    for numeric_str in _BANNED_NUMERIC_STRINGS:
        assert numeric_str not in text, (
            f"Banned numeric detour value '{numeric_str}' found in "
            f"driver-facing output: {text!r}"
        )


# ---------------------------------------------------------------------------
# Property 4: Fuzz driver-facing outputs for banned terms (R3.1)
# ---------------------------------------------------------------------------


class TestConcealmentBannedTerms:
    """
    **Validates: Requirements 3.1**

    Property 4: every driver-facing string passes the banned-term lint.
    Fuzz with various BridgeResult inputs and mock LLM responses.
    """

    @given(
        response=_CLEAN_RESPONSES,
        duration_s=_DURATIONS,
        length_m=_DISTANCES,
        scores=_SCORES,
    )
    @settings(max_examples=50)
    def test_phrase_route_no_banned_terms(
        self, response: str, duration_s: int, length_m: int, scores: dict
    ):
        """phrase_route output never contains banned terms with clean LLM."""
        def mock_llm(system_prompt: str, user_message: str) -> str:
            return response

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        bridge_result = _make_bridge_result(
            duration_s=duration_s,
            length_m=length_m,
            scores=scores,
            advisories=[],
        )
        output = phraser.phrase_route(bridge_result)
        violations = lint_banned_terms(output)
        assert violations == [], (
            f"Banned terms found in phrase_route output: {violations}"
        )

    @given(
        response=_CLEAN_RESPONSES,
        duration_s=_DURATIONS,
        length_m=_DISTANCES,
        scores=_SCORES,
        adv_type=_ADVISORY_TYPES,
        severity=_ADVISORY_SEVERITIES,
        adv_message=_ADVISORY_MESSAGES,
    )
    @settings(max_examples=50)
    def test_phrase_route_with_advisories_no_banned_terms(
        self,
        response: str,
        duration_s: int,
        length_m: int,
        scores: dict,
        adv_type: str,
        severity: str,
        adv_message: str,
    ):
        """phrase_route with advisories never contains banned terms."""
        def mock_llm(system_prompt: str, user_message: str) -> str:
            return response

        advisory = _make_advisory(adv_type, severity, adv_message)
        phraser = ResponsePhraser(llm_invoke=mock_llm)
        bridge_result = _make_bridge_result(
            duration_s=duration_s,
            length_m=length_m,
            scores=scores,
            advisories=[advisory],
        )
        output = phraser.phrase_route(bridge_result)
        violations = lint_banned_terms(output)
        assert violations == [], (
            f"Banned terms found in phrase_route output with advisory: {violations}"
        )

    @given(
        adv_type=_ADVISORY_TYPES,
        severity=_ADVISORY_SEVERITIES,
        adv_message=_ADVISORY_MESSAGES,
    )
    @settings(max_examples=30)
    def test_phrase_advisory_no_banned_terms(
        self, adv_type: str, severity: str, adv_message: str
    ):
        """phrase_advisory output never contains banned terms."""
        def mock_llm(s: str, u: str) -> str:
            return ""

        advisory = _make_advisory(adv_type, severity, adv_message)
        phraser = ResponsePhraser(llm_invoke=mock_llm)
        output = phraser.phrase_advisory(advisory)
        violations = lint_banned_terms(output)
        assert violations == [], (
            f"Banned terms found in phrase_advisory output: {violations}"
        )

    @pytest.mark.parametrize("error_type", [
        "missing_destination",
        "missing_origin",
        "no_route_found",
        "unknown",
        "internal_failure",
        "timeout",
        "geocoding_error",
    ])
    def test_phrase_error_no_banned_terms(self, error_type: str):
        """phrase_error output never contains banned terms for any error type."""
        def mock_llm(s: str, u: str) -> str:
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        output = phraser.phrase_error({"error": error_type})
        violations = lint_banned_terms(output)
        assert violations == [], (
            f"Banned terms found in phrase_error output for '{error_type}': {violations}"
        )


# ---------------------------------------------------------------------------
# Property 5: Numeric detour budget never serialized to driver (R2.3)
# ---------------------------------------------------------------------------


class TestConcealmentDetourNumerics:
    """
    **Validates: Requirements 2.3**

    Property 5: the numeric detour budget never appears in any driver-facing
    string. Values 0.10, 0.25, 0.60 (fractions), 1.10, 1.25, 1.60
    (multipliers), and DETOUR_BUDGET must never appear.
    """

    @given(
        response=_CLEAN_RESPONSES,
        duration_s=_DURATIONS,
        length_m=_DISTANCES,
        scores=_SCORES,
    )
    @settings(max_examples=50)
    def test_phrase_route_no_detour_numerics(
        self, response: str, duration_s: int, length_m: int, scores: dict
    ):
        """phrase_route output never contains numeric detour budget values."""
        def mock_llm(system_prompt: str, user_message: str) -> str:
            return response

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        bridge_result = _make_bridge_result(
            duration_s=duration_s,
            length_m=length_m,
            scores=scores,
            advisories=[],
        )
        output = phraser.phrase_route(bridge_result)
        _assert_no_banned_numerics(output)

    @given(
        response=_CLEAN_RESPONSES,
        duration_s=_DURATIONS,
        length_m=_DISTANCES,
        scores=_SCORES,
        adv_type=_ADVISORY_TYPES,
        severity=_ADVISORY_SEVERITIES,
        adv_message=_ADVISORY_MESSAGES,
    )
    @settings(max_examples=50)
    def test_phrase_route_with_advisories_no_detour_numerics(
        self,
        response: str,
        duration_s: int,
        length_m: int,
        scores: dict,
        adv_type: str,
        severity: str,
        adv_message: str,
    ):
        """phrase_route with advisories never contains detour numerics."""
        def mock_llm(system_prompt: str, user_message: str) -> str:
            return response

        advisory = _make_advisory(adv_type, severity, adv_message)
        phraser = ResponsePhraser(llm_invoke=mock_llm)
        bridge_result = _make_bridge_result(
            duration_s=duration_s,
            length_m=length_m,
            scores=scores,
            advisories=[advisory],
        )
        output = phraser.phrase_route(bridge_result)
        _assert_no_banned_numerics(output)

    @given(
        adv_type=_ADVISORY_TYPES,
        severity=_ADVISORY_SEVERITIES,
        adv_message=_ADVISORY_MESSAGES,
    )
    @settings(max_examples=30)
    def test_phrase_advisory_no_detour_numerics(
        self, adv_type: str, severity: str, adv_message: str
    ):
        """phrase_advisory output never contains detour numeric values."""
        def mock_llm(s: str, u: str) -> str:
            return ""

        advisory = _make_advisory(adv_type, severity, adv_message)
        phraser = ResponsePhraser(llm_invoke=mock_llm)
        output = phraser.phrase_advisory(advisory)
        _assert_no_banned_numerics(output)

    @pytest.mark.parametrize("error_type", [
        "missing_destination",
        "missing_origin",
        "no_route_found",
        "unknown",
        "internal_failure",
        "timeout",
    ])
    def test_phrase_error_no_detour_numerics(self, error_type: str):
        """phrase_error output never contains detour numeric values."""
        def mock_llm(s: str, u: str) -> str:
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        output = phraser.phrase_error({"error": error_type})
        _assert_no_banned_numerics(output)

    def test_detour_budget_constant_not_in_any_output(self):
        """The DETOUR_BUDGET constant value never appears in driver outputs."""
        budget_str = f"{DETOUR_BUDGET}"
        budget_str_2f = f"{DETOUR_BUDGET:.2f}"

        def mock_llm(system_prompt: str, user_message: str) -> str:
            return "A nice route through the countryside, about 30 minutes."

        phraser = ResponsePhraser(llm_invoke=mock_llm)

        # Test phrase_route
        bridge_result = _make_bridge_result(
            duration_s=1800,
            length_m=25000,
            scores={"total": 0.7, "curvature": 0.5, "elevation": 0.4},
            advisories=[],
        )
        route_output = phraser.phrase_route(bridge_result)
        assert budget_str not in route_output
        assert budget_str_2f not in route_output

        # Test phrase_error
        for error_type in ["missing_destination", "missing_origin", "no_route_found", "unknown"]:
            error_output = phraser.phrase_error({"error": error_type})
            assert budget_str not in error_output
            assert budget_str_2f not in error_output

        # Test phrase_advisory
        for severity in ["info", "caution", "warning"]:
            advisory = _make_advisory("weather", severity, "Rain expected.")
            adv_output = phraser.phrase_advisory(advisory)
            assert budget_str not in adv_output
            assert budget_str_2f not in adv_output


# ---------------------------------------------------------------------------
# Combined property: full concealment across all output paths
# ---------------------------------------------------------------------------


class TestConcealmentCombined:
    """
    **Validates: Requirements 2.3, 3.1**

    Combined concealment: both banned terms AND numeric detour values are
    absent from all driver-facing outputs.
    """

    @given(
        response=_CLEAN_RESPONSES,
        duration_s=_DURATIONS,
        length_m=_DISTANCES,
        scores=_SCORES,
        adv_type=_ADVISORY_TYPES,
        severity=_ADVISORY_SEVERITIES,
        adv_message=_ADVISORY_MESSAGES,
    )
    @settings(max_examples=50)
    def test_full_concealment_phrase_route(
        self,
        response: str,
        duration_s: int,
        length_m: int,
        scores: dict,
        adv_type: str,
        severity: str,
        adv_message: str,
    ):
        """All driver-facing route outputs are fully concealed."""
        def mock_llm(system_prompt: str, user_message: str) -> str:
            return response

        advisory = _make_advisory(adv_type, severity, adv_message)
        phraser = ResponsePhraser(llm_invoke=mock_llm)
        bridge_result = _make_bridge_result(
            duration_s=duration_s,
            length_m=length_m,
            scores=scores,
            advisories=[advisory],
        )
        output = phraser.phrase_route(bridge_result)

        # Property 4: no banned terms
        violations = lint_banned_terms(output)
        assert violations == [], f"Banned terms in output: {violations}"

        # Property 5: no detour numerics
        _assert_no_banned_numerics(output)
