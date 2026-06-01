"""
ResponsePhraser — translates internal routing results into driver-facing language.

Two jobs:
1. Restate the base agent's rationale (which may contain internal terms) in
   experiential, driver-facing language (R3.2, R3.3).
2. Relay advisories from the vehicle-environment-awareness layer as plain
   sentences (R5.3).

A lint pass over the final string asserts none of the banned internal terms
appear (R3.1). A failing lint blocks the response and triggers a re-phrase.

Requirements: R3.1, R3.2, R3.3, R5.3
Design reference: Components and Interfaces / ResponsePhraser, Correctness Properties / Property 4
"""

from __future__ import annotations

import re
from typing import Callable

from conversation.routing_bridge import BridgeResult
from models import Advisory


# ---------------------------------------------------------------------------
# Banned terms (R3.1)
# ---------------------------------------------------------------------------

BANNED_TERMS: list[str] = [
    "reshaping",
    "weight",
    "weights",
    "weight vector",
    "candidate",
    "candidates",
    "detour budget",
    "detour tolerance",
    "score",
    "scoring",
    "threshold",
    "polyline",
    "iteration",
]


# ---------------------------------------------------------------------------
# Lint function
# ---------------------------------------------------------------------------


def lint_banned_terms(text: str) -> list[str]:
    """
    Check a string for banned internal terms.

    Returns a list of found banned terms (empty list means clean).
    Matching is case-insensitive. Multi-word terms are matched as substrings.

    Args:
        text: The driver-facing string to check.

    Returns:
        List of banned terms found in the text (empty = clean).
    """
    found: list[str] = []
    lower_text = text.lower()
    for term in BANNED_TERMS:
        if term.lower() in lower_text:
            found.append(term)
    return found


# ---------------------------------------------------------------------------
# System prompt for the LLM
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a friendly driving assistant describing a route to a driver.

Rules:
- Describe routes in experiential, driver-facing language.
- Talk about what the driver will see, feel, and experience on the road.
- Use phrases like "a windier road through the hills" or "a quick highway stretch".
- Mention approximate time differences in plain language ("about ten minutes longer").
- Keep responses concise — two to three sentences maximum.
- NEVER use any of these internal terms: reshaping, weight, weights, weight vector, \
candidate, candidates, detour budget, detour tolerance, score, scoring, threshold, \
polyline, iteration.
- If there are advisories (weather or cold conditions), relay them as plain sentences \
at the end (e.g. "Heads up: rain is expected along part of the route").
"""

_REPHRASE_PROMPT = """\
Your previous response contained banned internal terms that must never be shown to a \
driver. Rewrite the response WITHOUT using any of these terms: {banned_terms}.

Remember:
- Describe routes in experiential, driver-facing language only.
- Talk about what the driver will see, feel, and experience.
- NEVER use: reshaping, weight, weights, weight vector, candidate, candidates, \
detour budget, detour tolerance, score, scoring, threshold, polyline, iteration.

Original response to rewrite:
{original}
"""

_MAX_REPHRASE_RETRIES = 3


# ---------------------------------------------------------------------------
# ResponsePhraser class
# ---------------------------------------------------------------------------


class ResponsePhraser:
    """
    Translates internal routing results into driver-facing language.

    Uses an LLM to restate route rationale in experiential terms and relays
    advisories as plain sentences. Runs a banned-term lint pass on every
    output; a failing lint triggers a re-phrase (up to a max retry count).

    The constructor takes an `llm_invoke` callable for testability (same
    pattern as NLUExtractor).
    """

    def __init__(self, llm_invoke: Callable[[str, str], str]) -> None:
        """
        Args:
            llm_invoke: A callable that takes (system_prompt, user_message) and
                        returns the LLM's text response.
        """
        self._llm_invoke = llm_invoke

    def phrase_route(self, bridge_result: BridgeResult) -> str:
        """
        Produce a driver-facing response from a BridgeResult.

        Steps:
        1. Build a context message from the route data and advisories.
        2. Call the LLM to produce experiential language.
        3. Run banned-term lint on the output.
        4. If lint fails, re-phrase (up to _MAX_REPHRASE_RETRIES times).

        Args:
            bridge_result: The structured result from the routing bridge.

        Returns:
            A clean, driver-facing string describing the route.

        Raises:
            ValueError: If the response still contains banned terms after
                        max retries (should not happen in practice).
        """
        if not bridge_result.success:
            return self.phrase_error(bridge_result.error or {})

        # Build context for the LLM
        context = self._build_route_context(bridge_result)

        # First attempt
        response = self._llm_invoke(_SYSTEM_PROMPT, context)

        # Lint and re-phrase loop
        for _ in range(_MAX_REPHRASE_RETRIES):
            violations = lint_banned_terms(response)
            if not violations:
                return response

            # Re-phrase: ask LLM to rewrite without banned terms
            rephrase_msg = _REPHRASE_PROMPT.format(
                banned_terms=", ".join(violations),
                original=response,
            )
            response = self._llm_invoke(_SYSTEM_PROMPT, rephrase_msg)

        # Final check after all retries
        violations = lint_banned_terms(response)
        if violations:
            raise ValueError(
                f"Response still contains banned terms after "
                f"{_MAX_REPHRASE_RETRIES} retries: {violations}"
            )

        return response

    def phrase_advisory(self, advisory: Advisory) -> str:
        """
        Convert a single advisory to a plain, driver-facing sentence.

        Does not use the LLM — advisories are simple enough to template.

        Args:
            advisory: An Advisory object (weather or cold type).

        Returns:
            A plain-language sentence describing the advisory.
        """
        severity_prefix = {
            "info": "Just so you know",
            "caution": "Heads up",
            "warning": "Important",
        }
        prefix = severity_prefix.get(advisory.severity, "Note")
        return f"{prefix}: {advisory.message}"

    def phrase_error(self, error: dict) -> str:
        """
        Convert an error to a driver-facing message without internals.

        Args:
            error: Error information dict from BridgeResult.

        Returns:
            A plain-language error message safe for the driver.
        """
        error_type = error.get("error", "unknown")

        if error_type == "missing_destination":
            return "I need to know where you'd like to go before I can find a route."
        elif error_type == "missing_origin":
            return "I need to know where you're starting from to find a route."
        elif error_type == "no_route_found":
            return "I couldn't find a route there. Could you try a different destination?"
        else:
            return "I ran into a problem finding that route. Could you try again?"

    def _build_route_context(self, bridge_result: BridgeResult) -> str:
        """
        Build a context message for the LLM from route data.

        Includes route summary info and any advisories to relay.
        """
        parts: list[str] = []

        route = bridge_result.route
        if route is not None:
            summary = route.candidate.summary
            duration_min = summary.duration_s // 60
            distance_km = summary.length_m / 1000.0

            parts.append(
                f"Route found: {distance_km:.1f} km, approximately {duration_min} minutes."
            )

            # Include scores context for the LLM to describe experientially
            if bridge_result.scores:
                scores = bridge_result.scores
                total = scores.get("total", 0)
                curvature = scores.get("curvature", 0)
                elevation = scores.get("elevation", 0)

                if curvature > 0.6:
                    parts.append("The route has plenty of curves and winding sections.")
                if elevation > 0.6:
                    parts.append("The route includes some elevation changes and hills.")
                if total > 0.7:
                    parts.append("Overall this is a very engaging drive.")

        # Advisories
        if bridge_result.advisories:
            advisory_texts = [
                self.phrase_advisory(adv) for adv in bridge_result.advisories
            ]
            parts.append("Advisories to relay: " + " ".join(advisory_texts))

        return "\n".join(parts) if parts else "A route was found. Describe it briefly."
