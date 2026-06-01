"""
Unit tests for NLUExtractor with mocked LLM.

Validates:
- Destination-only message → destination set, intent=None, detour_class="unknown" (R1.1)
- Fun-intent message → destination set, intent="fun", detour_class may be "unknown" (R2.1)
- Intent-without-detour message → destination set, intent="scenic", detour_class="unknown" (R2.1)
- Distinguishes "no intent expressed" (intent=None) from "ambiguous intent" (intent="blend")

Requirements: R1.1, R2.1
Design reference: Components and Interfaces / NLUExtractor
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from conversation.nlu_extractor import NLUExtractor, NLUResult


def _make_mock_llm(response_data: dict):
    """Create a mock LLM function that returns a fixed JSON response."""

    def mock_llm(system_prompt: str, user_message: str) -> str:
        return json.dumps(response_data)

    return mock_llm


# ---------------------------------------------------------------------------
# Destination-only message (R1.1)
# ---------------------------------------------------------------------------


class TestDestinationOnlyMessage:
    """A message with only a destination and no intent → normal route."""

    def test_destination_extracted_intent_is_none(self):
        """'take me downtown' → destination='downtown', intent=None."""
        mock_llm = _make_mock_llm({
            "destination": "downtown",
            "intent": None,
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("take me downtown")

        assert result.destination == "downtown"
        assert result.intent is None
        assert result.detour_class == "unknown"

    def test_destination_only_no_questions_needed(self):
        """A destination-only message should not trigger intent or detour."""
        mock_llm = _make_mock_llm({
            "destination": "the airport",
            "intent": None,
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("get me to the airport")

        assert result.destination == "the airport"
        assert result.intent is None
        assert result.detour_class == "unknown"


# ---------------------------------------------------------------------------
# Fun-intent message (R2.1)
# ---------------------------------------------------------------------------


class TestFunIntentMessage:
    """A message expressing fun intent → intent='fun', destination set."""

    def test_fun_intent_with_destination(self):
        """'something fun to the coast' → destination='the coast', intent='fun'."""
        mock_llm = _make_mock_llm({
            "destination": "the coast",
            "intent": "fun",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("something fun to the coast")

        assert result.destination == "the coast"
        assert result.intent == "fun"
        assert result.detour_class == "unknown"

    def test_fun_intent_with_detour_willingness(self):
        """Fun intent with explicit detour willingness."""
        mock_llm = _make_mock_llm({
            "destination": "the coast",
            "intent": "fun",
            "detour_class": "lots",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("something fun to the coast, I've got all afternoon")

        assert result.destination == "the coast"
        assert result.intent == "fun"
        assert result.detour_class == "lots"


# ---------------------------------------------------------------------------
# Intent-without-detour message (R2.1)
# ---------------------------------------------------------------------------


class TestIntentWithoutDetour:
    """A message with intent but no detour willingness → detour_class='unknown'."""

    def test_scenic_intent_no_detour(self):
        """'scenic route to the mountains' → intent='scenic', detour_class='unknown'."""
        mock_llm = _make_mock_llm({
            "destination": "the mountains",
            "intent": "scenic",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("scenic route to the mountains")

        assert result.destination == "the mountains"
        assert result.intent == "scenic"
        assert result.detour_class == "unknown"

    def test_fun_intent_no_detour(self):
        """Fun intent without detour info defaults detour_class to 'unknown'."""
        mock_llm = _make_mock_llm({
            "destination": "the lake",
            "intent": "fun",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("take me somewhere fun near the lake")

        assert result.destination == "the lake"
        assert result.intent == "fun"
        assert result.detour_class == "unknown"


# ---------------------------------------------------------------------------
# Distinguishing "no intent expressed" from "ambiguous intent"
# ---------------------------------------------------------------------------


class TestIntentDistinction:
    """
    Critical distinction:
    - intent=None → no intent expressed → normal route (R1.1)
    - intent="blend" → ambiguous/mixed intent → base agent's blend default
    """

    def test_no_intent_expressed_is_none(self):
        """No intent in message → intent field is Python None, not the string 'none'."""
        mock_llm = _make_mock_llm({
            "destination": "work",
            "intent": None,
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("take me to work")

        assert result.intent is None
        assert result.intent != "none"

    def test_ambiguous_intent_is_blend(self):
        """Ambiguous intent → intent='blend', not None."""
        mock_llm = _make_mock_llm({
            "destination": "the coast",
            "intent": "blend",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("something scenic and fun to the coast")

        assert result.intent == "blend"
        assert result.intent is not None

    def test_none_string_from_llm_treated_as_no_intent(self):
        """If LLM returns the string 'none' instead of null, normalize to None."""
        mock_llm = _make_mock_llm({
            "destination": "home",
            "intent": "none",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("just get me home")

        # "none" string is invalid per our schema → normalized to None
        assert result.intent is None


# ---------------------------------------------------------------------------
# Edge cases and robustness
# ---------------------------------------------------------------------------


class TestNLUEdgeCases:
    """Edge cases: invalid LLM responses, missing fields."""

    def test_invalid_json_returns_empty_result(self):
        """If LLM returns garbage, return empty NLUResult."""
        def bad_llm(system_prompt, user_message):
            return "this is not json at all"

        extractor = NLUExtractor(llm_invoke=bad_llm)
        result = extractor.extract("take me downtown")

        assert result.destination is None
        assert result.intent is None
        assert result.detour_class == "unknown"

    def test_missing_fields_use_defaults(self):
        """Missing fields in JSON → defaults applied."""
        mock_llm = _make_mock_llm({
            "destination": "the park",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("go to the park")

        assert result.destination == "the park"
        assert result.intent is None
        assert result.detour_class == "unknown"

    def test_invalid_intent_value_normalized_to_none(self):
        """Invalid intent value from LLM → treated as no intent."""
        mock_llm = _make_mock_llm({
            "destination": "downtown",
            "intent": "adventure",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("take me on an adventure downtown")

        assert result.intent is None

    def test_invalid_detour_class_normalized_to_unknown(self):
        """Invalid detour_class from LLM → defaults to 'unknown'."""
        mock_llm = _make_mock_llm({
            "destination": "downtown",
            "intent": "scenic",
            "detour_class": "medium",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("scenic route downtown")

        assert result.detour_class == "unknown"

    def test_no_destination_in_message(self):
        """Message with no destination → destination is None."""
        mock_llm = _make_mock_llm({
            "destination": None,
            "intent": "fun",
            "detour_class": "unknown",
        })
        extractor = NLUExtractor(llm_invoke=mock_llm)
        result = extractor.extract("I want something fun")

        assert result.destination is None
        assert result.intent == "fun"
