"""
Unit tests for ResponsePhraser with mocked LLM.

Validates:
- lint_banned_terms detects each banned term (R3.1)
- lint_banned_terms returns empty list for clean text (R3.1)
- lint_banned_terms is case-insensitive (R3.1)
- phrase_route with mocked LLM produces clean output (R3.2, R3.3)
- phrase_route re-phrases when first attempt contains banned terms (R3.1)
- phrase_advisory converts weather advisory to plain sentence (R5.3)
- phrase_advisory converts cold advisory to plain sentence (R5.3)
- phrase_error produces driver-facing error message without internals (R3.1)
- Re-phrase loop has a max retry limit (R3.1)

Requirements: R3.1, R3.2, R3.3, R5.3
Design reference: Components and Interfaces / ResponsePhraser, Correctness Properties / Property 4
"""

import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from conversation.response_phraser import (
    BANNED_TERMS,
    ResponsePhraser,
    lint_banned_terms,
    _MAX_REPHRASE_RETRIES,
)
from conversation.routing_bridge import BridgeResult
from models import Advisory, Candidate, RouteSummary, ScoredCandidate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_bridge_result(
    success: bool = True,
    duration_s: int = 1200,
    length_m: int = 15000,
    scores: dict | None = None,
    advisories: list[Advisory] | None = None,
    error: dict | None = None,
) -> BridgeResult:
    """Create a BridgeResult for testing."""
    if not success:
        return BridgeResult(success=False, error=error or {"error": "unknown"})

    candidate = Candidate(
        polyline="encoded_polyline_data",
        points=[(52.5, 13.4), (52.6, 13.5)],
        summary=RouteSummary(duration_s=duration_s, length_m=length_m),
        spans=[],
        actions=[],
    )
    scored = ScoredCandidate(
        candidate=candidate,
        scores=scores or {"total": 0.75, "curvature": 0.8, "elevation": 0.6},
        degraded=[],
    )
    return BridgeResult(
        success=True,
        route=scored,
        scores=scored.scores,
        advisories=advisories or [],
    )


# ---------------------------------------------------------------------------
# lint_banned_terms — detects each banned term (R3.1)
# ---------------------------------------------------------------------------


class TestLintBannedTermsDetection:
    """lint_banned_terms detects each banned term."""

    @pytest.mark.parametrize("term", BANNED_TERMS)
    def test_detects_each_banned_term(self, term: str):
        """Each banned term is detected when present in text."""
        text = f"The route uses {term} to determine the path."
        found = lint_banned_terms(text)
        assert term in found

    def test_detects_multiple_banned_terms(self):
        """Multiple banned terms in one string are all reported."""
        text = "The scoring threshold for this candidate is high."
        found = lint_banned_terms(text)
        assert "scoring" in found
        assert "threshold" in found
        assert "candidate" in found


# ---------------------------------------------------------------------------
# lint_banned_terms — returns empty list for clean text (R3.1)
# ---------------------------------------------------------------------------


class TestLintBannedTermsClean:
    """lint_banned_terms returns empty list for clean text."""

    def test_clean_text_returns_empty(self):
        """A driver-facing sentence with no banned terms passes lint."""
        text = "I found a winding road through the hills, about ten minutes longer."
        found = lint_banned_terms(text)
        assert found == []

    def test_empty_string_returns_empty(self):
        """Empty string passes lint."""
        assert lint_banned_terms("") == []

    def test_advisory_text_is_clean(self):
        """Typical advisory text passes lint."""
        text = "Heads up: rain is expected along part of the route."
        assert lint_banned_terms(text) == []


# ---------------------------------------------------------------------------
# lint_banned_terms — case-insensitive (R3.1)
# ---------------------------------------------------------------------------


class TestLintBannedTermsCaseInsensitive:
    """lint_banned_terms is case-insensitive."""

    def test_uppercase_detected(self):
        """Banned terms in uppercase are detected."""
        text = "The POLYLINE data shows the route."
        found = lint_banned_terms(text)
        assert "polyline" in found

    def test_mixed_case_detected(self):
        """Banned terms in mixed case are detected."""
        text = "The Scoring method uses Threshold values."
        found = lint_banned_terms(text)
        assert "scoring" in found
        assert "threshold" in found

    def test_title_case_detected(self):
        """Title case banned terms are detected."""
        text = "Reshaping the route Iteration by Iteration."
        found = lint_banned_terms(text)
        assert "reshaping" in found
        assert "iteration" in found


# ---------------------------------------------------------------------------
# phrase_route — mocked LLM produces clean output (R3.2, R3.3)
# ---------------------------------------------------------------------------


class TestPhraseRouteClean:
    """phrase_route with mocked LLM produces clean output."""

    def test_clean_response_returned_directly(self):
        """When LLM returns clean text, it's returned without re-phrasing."""
        clean_response = (
            "I found a winding road through the hills with some nice elevation "
            "changes. It's about 20 minutes and covers 15 km."
        )

        def mock_llm(system_prompt: str, user_message: str) -> str:
            return clean_response

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_route(_make_bridge_result())

        assert result == clean_response
        assert lint_banned_terms(result) == []

    def test_includes_advisory_context(self):
        """Advisories are included in the LLM context for phrasing."""
        calls: list[str] = []

        def mock_llm(system_prompt: str, user_message: str) -> str:
            calls.append(user_message)
            return "A winding route with rain expected along part of it."

        advisory = Advisory(
            type="weather",
            severity="caution",
            message="Rain expected along the northern section.",
        )
        bridge_result = _make_bridge_result(advisories=[advisory])

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        phraser.phrase_route(bridge_result)

        # The advisory should appear in the context sent to the LLM
        assert any("rain" in call.lower() or "advisory" in call.lower() for call in calls)


# ---------------------------------------------------------------------------
# phrase_route — re-phrases when first attempt contains banned terms (R3.1)
# ---------------------------------------------------------------------------


class TestPhraseRouteRephrase:
    """phrase_route re-phrases when first attempt contains banned terms."""

    def test_rephrases_on_banned_term(self):
        """If first LLM response has a banned term, a re-phrase is triggered."""
        call_count = [0]

        def mock_llm(system_prompt: str, user_message: str) -> str:
            call_count[0] += 1
            if call_count[0] == 1:
                # First attempt contains a banned term
                return "The route has a high score for curves."
            else:
                # Re-phrase is clean
                return "The route has plenty of exciting curves ahead."

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_route(_make_bridge_result())

        assert call_count[0] == 2
        assert result == "The route has plenty of exciting curves ahead."
        assert lint_banned_terms(result) == []

    def test_multiple_rephrases_until_clean(self):
        """Multiple re-phrase attempts until a clean response is produced."""
        call_count = [0]

        def mock_llm(system_prompt: str, user_message: str) -> str:
            call_count[0] += 1
            if call_count[0] <= 2:
                # First two attempts contain banned terms
                return "The candidate route has good scoring."
            else:
                # Third attempt is clean
                return "This route takes you through beautiful winding roads."

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_route(_make_bridge_result())

        assert call_count[0] == 3
        assert result == "This route takes you through beautiful winding roads."
        assert lint_banned_terms(result) == []


# ---------------------------------------------------------------------------
# phrase_advisory — weather advisory (R5.3)
# ---------------------------------------------------------------------------


class TestPhraseAdvisoryWeather:
    """phrase_advisory converts weather advisory to plain sentence."""

    def test_weather_caution(self):
        """Weather caution advisory becomes a plain sentence."""
        advisory = Advisory(
            type="weather",
            severity="caution",
            message="Rain expected along the northern section.",
        )

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_advisory(advisory)

        assert "Heads up" in result
        assert "Rain expected along the northern section" in result

    def test_weather_warning(self):
        """Weather warning advisory uses 'Important' prefix."""
        advisory = Advisory(
            type="weather",
            severity="warning",
            message="Heavy fog reducing visibility to under 100m.",
        )

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_advisory(advisory)

        assert "Important" in result
        assert "Heavy fog" in result

    def test_weather_info(self):
        """Weather info advisory uses 'Just so you know' prefix."""
        advisory = Advisory(
            type="weather",
            severity="info",
            message="Light clouds expected but no rain.",
        )

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_advisory(advisory)

        assert "Just so you know" in result
        assert "Light clouds" in result


# ---------------------------------------------------------------------------
# phrase_advisory — cold advisory (R5.3)
# ---------------------------------------------------------------------------


class TestPhraseAdvisoryCold:
    """phrase_advisory converts cold advisory to plain sentence."""

    def test_cold_caution(self):
        """Cold caution advisory becomes a plain sentence."""
        advisory = Advisory(
            type="cold",
            severity="caution",
            message="Tires may need a few minutes to warm up in current conditions.",
        )

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_advisory(advisory)

        assert "Heads up" in result
        assert "Tires may need" in result

    def test_cold_warning(self):
        """Cold warning advisory uses 'Important' prefix."""
        advisory = Advisory(
            type="cold",
            severity="warning",
            message="Engine temperature is very low; consider a warm-up period.",
        )

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_advisory(advisory)

        assert "Important" in result
        assert "Engine temperature" in result


# ---------------------------------------------------------------------------
# phrase_error — driver-facing error without internals (R3.1)
# ---------------------------------------------------------------------------


class TestPhraseError:
    """phrase_error produces driver-facing error message without internals."""

    def test_missing_destination_error(self):
        """Missing destination error is phrased for the driver."""

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_error({"error": "missing_destination"})

        assert "where" in result.lower()
        assert lint_banned_terms(result) == []

    def test_missing_origin_error(self):
        """Missing origin error is phrased for the driver."""

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_error({"error": "missing_origin"})

        assert "starting" in result.lower() or "where" in result.lower()
        assert lint_banned_terms(result) == []

    def test_unknown_error(self):
        """Unknown error type produces a generic driver-facing message."""

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_error({"error": "internal_failure", "details": "stack trace"})

        assert "problem" in result.lower() or "try again" in result.lower()
        # Must not leak internal details
        assert "stack trace" not in result
        assert "internal_failure" not in result
        assert lint_banned_terms(result) == []

    def test_no_route_found_error(self):
        """No route found error is phrased for the driver."""

        def mock_llm(s, u):
            return ""

        phraser = ResponsePhraser(llm_invoke=mock_llm)
        result = phraser.phrase_error({"error": "no_route_found"})

        assert "couldn't find" in result.lower() or "route" in result.lower()
        assert lint_banned_terms(result) == []


# ---------------------------------------------------------------------------
# Re-phrase loop max retry limit (R3.1)
# ---------------------------------------------------------------------------


class TestRephraseMaxRetries:
    """Verify the re-phrase loop has a max retry limit."""

    def test_raises_after_max_retries(self):
        """If LLM keeps returning banned terms, raises ValueError after max retries."""

        def stubborn_llm(system_prompt: str, user_message: str) -> str:
            # Always returns a banned term
            return "The scoring threshold is too high for this candidate."

        phraser = ResponsePhraser(llm_invoke=stubborn_llm)

        with pytest.raises(ValueError, match="banned terms after"):
            phraser.phrase_route(_make_bridge_result())

    def test_max_retries_count(self):
        """The LLM is called at most 1 (initial) + MAX_REPHRASE_RETRIES times."""
        call_count = [0]

        def stubborn_llm(system_prompt: str, user_message: str) -> str:
            call_count[0] += 1
            return "The scoring threshold is too high for this candidate."

        phraser = ResponsePhraser(llm_invoke=stubborn_llm)

        with pytest.raises(ValueError):
            phraser.phrase_route(_make_bridge_result())

        # 1 initial call + _MAX_REPHRASE_RETRIES re-phrase attempts
        assert call_count[0] == 1 + _MAX_REPHRASE_RETRIES
