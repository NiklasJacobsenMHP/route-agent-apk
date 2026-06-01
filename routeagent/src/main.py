"""
Route Shaping Agent — main entrypoint.

Full orchestration pipeline:
  1. Parse intent from free-text (LLM)
  2. Apply sporty vehicle adjustment if applicable
  3. Run generate → score → reshape loop (HERE API + deterministic scoring)
  4. Build response contract with LLM rationale

Requirements: R1–R11
"""

import json
import os
import logging

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()
log = app.logger

# ---------------------------------------------------------------------------
# LLM callable — uses Strands / Bedrock for intent parsing and rationale
# ---------------------------------------------------------------------------

async def _bedrock_llm(prompt: str):
    """Call Bedrock via boto3. Supports both Anthropic and Amazon Nova models."""
    import boto3

    bedrock = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "eu-west-1"))
    model_id = os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-lite-v1:0")

    # Amazon Nova uses the Converse API format
    if "nova" in model_id or "amazon" in model_id:
        response = bedrock.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 512, "temperature": 0.1},
        )
        text = response["output"]["message"]["content"][0]["text"]
    else:
        # Anthropic format
        response = bedrock.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 512,
                "messages": [{"role": "user", "content": prompt}],
            }),
        )
        body = json.loads(response["body"].read())
        text = body["content"][0]["text"]

    # Try to parse as JSON (for IntentParser), otherwise return raw text (for rationale)
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


async def _intent_llm(prompt: str) -> dict:
    """LLM callable for IntentParser — returns parsed JSON dict."""
    result = await _bedrock_llm(prompt)
    if isinstance(result, dict):
        return result
    # If the model returned text, try to extract JSON from it
    import re
    match = re.search(r'\{.*\}', result, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"LLM did not return valid JSON: {result[:200]}")


async def _rationale_llm(prompt: str) -> str:
    """LLM callable for ResponseBuilder rationale — returns raw text."""
    result = await _bedrock_llm(prompt)
    if isinstance(result, str):
        return result
    # If it returned a dict, extract text content
    return str(result)


# ---------------------------------------------------------------------------
# HERE API key retrieval — shared by routing and autosuggest
# ---------------------------------------------------------------------------

async def _get_here_api_key() -> str | None:
    """Retrieve the HERE API key from AgentCore Identity, falling back to env (R9).

    The key is never persisted; it is fetched per request and injected into the
    upstream HERE call. Returns None if it cannot be resolved (callers degrade
    gracefully rather than crash).
    """
    from bedrock_agentcore.services.identity import IdentityClient

    try:
        region = os.environ.get("AWS_REGION", "eu-west-1")
        identity_client = IdentityClient(region=region)

        # Get workload access token (auto-provided in AgentCore Runtime)
        workload_name = os.environ.get("WORKLOAD_IDENTITY_NAME", "routeagent")
        wat_response = identity_client.get_workload_access_token(workload_name=workload_name)
        agent_token = wat_response.get("token") or wat_response.get("workloadAccessToken", "")

        return await identity_client.get_api_key(
            provider_name="here-api-key",
            agent_identity_token=agent_token,
        )
    except Exception as exc:
        log.warning(f"Could not retrieve HERE API key from Identity: {exc}. Falling back to env var.")
        return os.environ.get("HERE_API_KEY") or os.environ.get("AGENTCORE_CREDENTIAL_HERE_API_KEY")


async def _handle_autosuggest(payload: dict):
    """Handle a place-autocomplete request, keeping the HERE key server-side.

    Expects payload: {"op": "autosuggest", "q": <text>, "at": "lat,lng"?, "limit": N?}
    Yields a single JSON chunk: {"items": [PlaceSuggestion, ...]}. On any upstream
    failure it yields an empty item list so the frontend dropdown simply closes.
    """
    import httpx
    from autosuggest import fetch_suggestions
    from config import AUTOSUGGEST_MAX_RESULTS, HERE_AUTOSUGGEST_TIMEOUT_S

    query = (payload.get("q") or "").strip()
    at = payload.get("at") or None
    try:
        limit = int(payload.get("limit", AUTOSUGGEST_MAX_RESULTS))
    except (TypeError, ValueError):
        limit = AUTOSUGGEST_MAX_RESULTS
    limit = max(1, min(limit, AUTOSUGGEST_MAX_RESULTS))

    if not query:
        yield json.dumps({"items": []})
        return

    api_key = await _get_here_api_key()

    async def _http_call(url, params):
        async with httpx.AsyncClient(timeout=HERE_AUTOSUGGEST_TIMEOUT_S) as client:
            response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    try:
        items = await fetch_suggestions(query, at, api_key, _http_call, limit=limit)
    except Exception as exc:
        log.warning(f"Autosuggest call failed: {exc}")
        items = []

    yield json.dumps({"items": items})


def _parse_stopovers(raw) -> list[str]:
    """Validate and normalize the optional ``stopovers`` payload field.

    Stopovers are mandatory via-points for routing, so HERE requires them as
    ``"lat,lng"`` coordinates (place names are not accepted). The frontend
    supplies coordinates when a stop is chosen from autocomplete. Any entry that
    is not a valid ``"lat,lng"`` pair is dropped with a warning rather than
    failing the whole request.

    Returns an ordered list of validated ``"lat,lng"`` strings (possibly empty).
    """
    if not isinstance(raw, list):
        if raw:
            log.warning(f"Ignoring 'stopovers' that is not a list: {type(raw).__name__}")
        return []

    stopovers: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            log.warning(f"Ignoring non-string stopover: {item!r}")
            continue
        parts = item.split(",")
        if len(parts) != 2:
            log.warning(f"Ignoring stopover that is not 'lat,lng': {item!r}")
            continue
        try:
            float(parts[0])
            float(parts[1])
        except ValueError:
            log.warning(f"Ignoring stopover with non-numeric coordinates: {item!r}")
            continue
        stopovers.append(item.strip())

    return stopovers


# ---------------------------------------------------------------------------
# Agent entrypoint
# ---------------------------------------------------------------------------

@app.entrypoint
async def invoke(payload: dict, context) -> None:
    """
    Route Shaping Agent handler.

    Expects payload:
    {
        "prompt": "make it scenic",
        "origin": "48.1351,11.5820",
        "destination": "47.3769,8.5417",
        "stopovers": ["48.50,11.30", ...],  // optional, ordered "lat,lng" stops
        "max_detour": 1.5,  // optional, default 1.4 = +40% over fastest
        "vehicle": {"type": "sporty"}  // optional
    }
    """
    from intent_parser import IntentParser
    from vehicle import VehicleProfile, apply_sporty_adjustment
    from orchestrator import Orchestrator
    from scorer import RouteScorer
    from here_client import HereClient
    from response_builder import ResponseBuilder
    from models import EmptyIntentError, ScoredCandidate
    from config import DETOUR_BUDGET

    # --- 0. Place autocomplete (separate op; no routing pipeline) ---
    if payload.get("op") == "autosuggest":
        async for chunk in _handle_autosuggest(payload):
            yield chunk
        return

    prompt = payload.get("prompt", "")
    origin = payload.get("origin", "")
    destination = payload.get("destination", "")
    vehicle_data = payload.get("vehicle")
    max_detour = payload.get("max_detour", DETOUR_BUDGET)
    stopovers = _parse_stopovers(payload.get("stopovers"))

    log.info("route-agent received request", extra={
        "prompt_length": len(prompt),
        "has_origin": bool(origin),
        "has_destination": bool(destination),
        "num_stopovers": len(stopovers),
        "max_detour": max_detour,
    })

    # Validate max_detour
    try:
        max_detour = float(max_detour)
        if max_detour < 1.0:
            max_detour = 1.0
        elif max_detour > 3.0:
            max_detour = 3.0
    except (TypeError, ValueError):
        max_detour = DETOUR_BUDGET

    # --- 1. Parse intent ---
    try:
        parser = IntentParser(llm=_intent_llm)
        intent = await parser.parse(prompt)
    except EmptyIntentError:
        yield json.dumps({
            "error": "empty_intent",
            "message": "A qualitative intent description is required.",
        })
        return
    except Exception as exc:
        yield json.dumps({
            "error": "intent_parse_failed",
            "message": str(exc),
        })
        return

    # --- 2. Apply sporty adjustment ---
    vehicle = VehicleProfile(type=vehicle_data["type"]) if vehicle_data else None
    intent = apply_sporty_adjustment(intent, vehicle)

    # --- 3. Validate origin/destination ---
    if not origin or not destination:
        yield json.dumps({
            "error": "missing_coordinates",
            "message": "Both 'origin' and 'destination' are required as 'lat,lng' strings.",
        })
        return

    # --- 4. Run orchestration (generate → score → reshape) ---
    # Retrieve the HERE API key from AgentCore Identity at runtime (R9)
    here_api_key = await _get_here_api_key()

    # Build HereClient with the API key injected into requests
    async def _here_route_with_key(params):
        import httpx
        from config import HERE_ROUTE_TIMEOUT_S
        from models import HereRouteError

        url = "https://router.hereapi.com/v8/routes"
        if here_api_key:
            params["apiKey"] = here_api_key

        # httpx doesn't handle list params well for HERE's via format
        # Convert list values to repeated params
        query_params = []
        for key, value in params.items():
            if isinstance(value, list):
                for v in value:
                    query_params.append((key, v))
            else:
                query_params.append((key, str(value)))

        log.info(f"HERE API call: {url} params={[(k,v) for k,v in query_params if k != 'apiKey']}")

        try:
            async with httpx.AsyncClient(timeout=HERE_ROUTE_TIMEOUT_S) as client:
                response = await client.get(url, params=query_params)
        except httpx.TimeoutException as exc:
            raise HereRouteError(f"HERE route call timed out", cause=exc) from exc
        except httpx.RequestError as exc:
            raise HereRouteError(f"HERE route call failed: {exc}", cause=exc) from exc
        if response.status_code != 200:
            error_body = ""
            try:
                error_body = response.text[:500]
            except Exception:
                pass
            log.error(f"HERE API error: HTTP {response.status_code} body={error_body}")
            raise HereRouteError(f"HERE route call returned HTTP {response.status_code}: {error_body}", status_code=response.status_code)
        return response.json()

    async def _here_landuse_with_key(params):
        import httpx
        from config import HERE_LANDUSE_TIMEOUT_S

        url = "https://browse.search.hereapi.com/v1/browse"
        if here_api_key:
            params["apiKey"] = here_api_key

        query_params = []
        for key, value in params.items():
            if isinstance(value, list):
                for v in value:
                    query_params.append((key, v))
            else:
                query_params.append((key, str(value)))

        try:
            async with httpx.AsyncClient(timeout=HERE_LANDUSE_TIMEOUT_S) as client:
                response = await client.get(url, params=query_params)
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            log.warning(f"HERE Browse API error: {exc}")
            raise

    here_client = HereClient(route_callable=_here_route_with_key, landuse_callable=_here_landuse_with_key)
    scorer = RouteScorer()
    orchestrator = Orchestrator(here_client=here_client, scorer=scorer)

    result = await orchestrator.run(
        origin=origin,
        dest=destination,
        weights=intent.weights,
        intent_kind=intent.kind,
        max_detour=max_detour,
        stopovers=stopovers,
    )

    # If orchestration returned an error dict, yield it
    if isinstance(result, dict):
        yield json.dumps(result)
        return

    # --- 5. Run advisory checks (post-selection, pre-response) ---
    from advisory_stage import AdvisoryStage
    from models import AdvisoryResult, VehicleTelemetry

    advisory_result = AdvisoryResult()  # default: empty advisories, both flags False
    try:
        # Parse telemetry from request if present
        telemetry = None
        if vehicle_data and "telemetry" in vehicle_data:
            t = vehicle_data["telemetry"]
            telemetry = VehicleTelemetry(
                engine_temp_c=float(t.get("engine_temp_c", 0)),
                tire_temp_c=float(t.get("tire_temp_c", 0)),
                ambient_temp_c=float(t["ambient_temp_c"]) if "ambient_temp_c" in t else None,
            )

        stage = AdvisoryStage(weather_source=None)  # TODO: wire real weather source via Gateway
        advisory_result = await stage.run(
            route=result.candidate,
            intent=intent,
            telemetry=telemetry,
        )
    except Exception as exc:
        log.warning(f"Advisory stage failed (fail-safe): {exc}")
        # advisory_result remains the default empty AdvisoryResult

    # --- 6. Build response with rationale ---
    builder = ResponseBuilder(llm=_rationale_llm)
    response = await builder.build_with_rationale(
        scored=result,
        intent=intent,
        iterations=0,  # TODO: track actual iteration count from orchestrator
        origin=origin,
        dest=destination,
        via_points=stopovers,  # surface the driver's stops as map waypoints
    )

    # --- 7. Merge advisory fields additively into the response ---
    response = builder.merge_advisory(response, advisory_result)

    yield json.dumps(response)


if __name__ == "__main__":
    app.run()
