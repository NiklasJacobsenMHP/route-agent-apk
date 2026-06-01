"""
Route Shaping Agent — AgentCore Gateway configuration documentation.

This module documents how the HERE Routing API v8 and HERE Browse API are
registered as AgentCore Gateway OpenAPI targets and how the HERE API key
flows securely from AgentCore Identity into each outbound request.

IMPORTANT — credential handling (R9):
  The HERE API key is stored exclusively in AgentCore Identity under the
  credential provider name "here-api-key". It is injected by the Gateway
  as the `apiKey` query parameter on every outbound HTTPS call to HERE.
  The key value MUST NOT appear in:
    - source code (including this file)
    - configuration files (.bedrock_agentcore.yaml, pyproject.toml, etc.)
    - environment variable definitions in infrastructure code
    - container images
    - test fixtures
    - any other artifact written to disk or committed to version control
    - log output, trace records, error messages, or response bodies (R9.2)

Requirements: R2, R9
Design reference: Components and Interfaces / HERE integration via Gateway
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


# ---------------------------------------------------------------------------
# Gateway target descriptors
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GatewayTarget:
    """
    Describes one AgentCore Gateway OpenAPI target.

    These objects are documentation / configuration helpers only.
    They do NOT hold credential values — the actual key is in AgentCore
    Identity and is injected at call time by the Gateway runtime.
    """

    name: str
    """Logical name of the Gateway target (matches .bedrock_agentcore.yaml)."""

    endpoint: str
    """Base URL of the upstream API."""

    openapi_schema: str
    """Path to the OpenAPI spec file relative to the routeagent directory."""

    mcp_tool_name_prefix: str
    """Prefix used when the Gateway exposes this target as MCP tools."""

    credential_provider_name: str
    """
    Name of the AgentCore Identity credential provider that holds the API key.
    The value itself is never stored here — only the reference name.
    """

    credential_location: Literal["QUERY_PARAM", "HEADER"]
    """Where the Gateway injects the credential in outbound requests."""

    credential_param_name: str
    """Query parameter or header name used to carry the credential."""

    description: str = ""


@dataclass(frozen=True)
class GatewayConfig:
    """
    Aggregates all AgentCore Gateway targets for the Route Shaping Agent.

    The HERE API key is stored in AgentCore Identity under the credential
    provider name referenced by each target's `credential_provider_name`
    field. The Gateway runtime resolves the credential at call time and
    injects it into the outbound HTTPS request — the key never touches
    agent code or configuration files.

    Operator setup (one-time, at deploy time):
        agentcore identity create-credential \\
            --name here-api-key \\
            --type API_KEY \\
            --value <HERE_API_KEY>   # <-- operator supplies the real key here,
                                     #     never committed to source control

    After that, every call routed through the Gateway automatically carries
    the key as `?apiKey=<value>` without any code change.
    """

    targets: list[GatewayTarget] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Singleton config — no key values, only structural references
# ---------------------------------------------------------------------------

HERE_GATEWAY_CONFIG = GatewayConfig(
    targets=[
        GatewayTarget(
            name="here-routing-v8",
            endpoint="https://router.hereapi.com",
            openapi_schema="gateway/here_routing_v8.yaml",
            mcp_tool_name_prefix="here_route",
            credential_provider_name="here-api-key",
            credential_location="QUERY_PARAM",
            credential_param_name="apiKey",
            description=(
                "HERE Routing API v8. Exposes GET /v8/routes as the "
                "`here_route` MCP tool. API key injected by AgentCore Identity."
            ),
        ),
        GatewayTarget(
            name="here-browse-v1",
            endpoint="https://browse.search.hereapi.com",
            openapi_schema="gateway/here_browse_v1.yaml",
            mcp_tool_name_prefix="here_landuse",
            credential_provider_name="here-api-key",
            credential_location="QUERY_PARAM",
            credential_param_name="apiKey",
            description=(
                "HERE Browse / POI Proximity API v1. Exposes GET /v1/browse "
                "as the `here_landuse` MCP tool for nature-proximity scoring. "
                "API key injected by AgentCore Identity."
            ),
        ),
    ]
)


# ---------------------------------------------------------------------------
# Runtime key-injection contract (documentation only)
# ---------------------------------------------------------------------------

def get_credential_provider_name() -> str:
    """
    Return the AgentCore Identity credential provider name for the HERE API key.

    This function exists so that HereClient and other callers have a single,
    auditable reference to the credential provider name rather than a
    hard-coded string scattered through the codebase.

    The actual key value is NEVER returned by this function — it is resolved
    exclusively by the AgentCore Gateway runtime at call time.
    """
    return "here-api-key"


def assert_no_key_in_value(value: str, context: str = "") -> None:
    """
    Raise ValueError if `value` looks like a raw HERE API key.

    Used as a defensive guard in logging and response-building code to
    prevent accidental key leakage (R9.2). A HERE API key is a long
    alphanumeric string; this heuristic flags any token of 40+ characters
    composed entirely of alphanumerics, hyphens, and underscores.

    Args:
        value:   The string to inspect.
        context: Optional description of where the value came from, included
                 in the error message to aid debugging without revealing the key.

    Raises:
        ValueError: If the value matches the HERE API key heuristic pattern.
    """
    import re

    # Heuristic: HERE API keys are long alphanumeric tokens (40+ chars) that
    # contain both letters and digits. Tokens that are all-hyphens (comment
    # dividers), all-letters (identifiers), or snake_case (Python names) are
    # excluded. This is the same logic used by the security scan (test_security.py).
    pattern = re.compile(r"[A-Za-z0-9_\-]{40,}")
    stripped = value.strip()
    if pattern.fullmatch(stripped):
        # Apply the same safe-token exclusions as the security scan.
        has_digit = any(c.isdigit() for c in stripped)
        all_hyphens = all(c == "-" for c in stripped)
        underscore_ratio = stripped.count("_") / len(stripped) if stripped else 0
        if has_digit and not all_hyphens and underscore_ratio <= 0.10:
            raise ValueError(
                f"Potential HERE API key detected in output"
                + (f" ({context})" if context else "")
                + ". Key values must never appear in logs, traces, or responses (R9.2)."
            )
