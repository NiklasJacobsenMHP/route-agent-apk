"""
NLUExtractor — structured LLM call that extracts partial slots from a driver message.

Parses a natural-language message into any slots it can find:
- destination (Optional[str]): where the driver wants to go
- intent (Optional[Literal["scenic", "fun", "blend", "none"]]): qualitative driving goal
- detour_class (Literal["quick", "some", "lots", "unknown"]): coarse detour willingness

Key distinction:
- intent=None means "no intent was expressed" → normal route (R1.1)
- intent="blend" means "ambiguous intent" → defer to base agent's blend default

Requirements: R1.1, R2.1
Design reference: Components and Interfaces / NLUExtractor
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional


@dataclass
class NLUResult:
    """
    Result of NLU extraction from a single driver message.

    Attributes:
        destination: Extracted destination string, or None if not mentioned.
        intent: Driving intent, or None if no intent was expressed.
                "none" is never returned — absence of intent is represented as None.
                "blend" represents ambiguous/mixed intent.
        detour_class: Coarse detour willingness. Defaults to "unknown" when
                      the driver didn't express a preference.
    """

    destination: Optional[str] = None
    intent: Optional[Literal["scenic", "fun", "blend", "none"]] = None
    detour_class: Literal["quick", "some", "lots", "unknown"] = "unknown"


# The system prompt instructs the LLM to return structured JSON
_SYSTEM_PROMPT = """\
You are a slot-extraction assistant for a driving route agent.
Given a driver's message, extract the following fields as JSON:

{
  "destination": <string or null — where the driver wants to go>,
  "intent": <"scenic", "fun", "blend", or null>,
  "detour_class": <"quick", "some", "lots", or "unknown">
}

Rules:
- "destination": Extract the place name if the driver mentions where they want to go. \
Use null if no destination is mentioned.
- "intent": Extract the driving intent ONLY if the driver explicitly expresses one.
  - "scenic" — the driver wants a scenic/beautiful route
  - "fun" — the driver wants a fun/spirited/exciting route
  - "blend" — the driver's intent is ambiguous or mixed (e.g. "scenic and fun")
  - null — the driver did NOT express any driving intent (just wants to get somewhere)
  IMPORTANT: Use null when no intent is expressed. Do NOT use "none" as a string value.
- "detour_class": How willing the driver is to take a longer route.
  - "quick" — wants minimal extra time ("keep it quick", "not too far out of the way")
  - "some" — moderate willingness ("a little longer is fine", "don't mind some extra")
  - "lots" — very willing ("I've got all afternoon", "take the long way")
  - "unknown" — the driver didn't mention detour willingness (DEFAULT)

Return ONLY valid JSON, no explanation.
"""


class NLUExtractor:
    """
    Extracts partial slot information from a driver message using a structured LLM call.

    The extractor is initialized with an LLM invocation function, making it
    testable with a mock. In production, this function wraps the Strands agent
    model call.
    """

    def __init__(self, llm_invoke: Callable[[str, str], str]) -> None:
        """
        Args:
            llm_invoke: A callable that takes (system_prompt, user_message) and
                        returns the LLM's text response.
        """
        self._llm_invoke = llm_invoke

    def extract(self, message: str) -> NLUResult:
        """
        Extract partial slots from a driver message.

        Args:
            message: The driver's natural-language message.

        Returns:
            NLUResult with whatever slots could be extracted.
            Fields that couldn't be determined are left at their defaults
            (None for destination/intent, "unknown" for detour_class).
        """
        raw_response = self._llm_invoke(_SYSTEM_PROMPT, message)
        return self._parse_response(raw_response)

    def _parse_response(self, raw: str) -> NLUResult:
        """Parse the LLM's JSON response into an NLUResult."""
        try:
            data = json.loads(raw.strip())
        except (json.JSONDecodeError, ValueError):
            # If the LLM returns invalid JSON, return empty result
            return NLUResult()

        destination = data.get("destination")
        intent = data.get("intent")
        detour_class = data.get("detour_class", "unknown")

        # Validate and normalize intent
        if intent not in ("scenic", "fun", "blend", None):
            # "none" string or any invalid value → treat as no intent expressed
            intent = None

        # Validate detour_class
        if detour_class not in ("quick", "some", "lots", "unknown"):
            detour_class = "unknown"

        # Ensure destination is a string or None
        if destination is not None and not isinstance(destination, str):
            destination = str(destination)

        return NLUResult(
            destination=destination,
            intent=intent,
            detour_class=detour_class,
        )
