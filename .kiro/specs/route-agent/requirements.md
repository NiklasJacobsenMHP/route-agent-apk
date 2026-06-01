# Requirements Document

## Introduction

The Route Shaping Agent takes a natural-language driving intent (e.g., "make it more scenic", "give me something fun in this sporty car") plus an origin and destination, and returns a single reshaped route optimized against soft, qualitative criteria — curves, elevation change, and proximity to nature or attractive streets — rather than the fastest path.

The agent reasons over real road data from the HERE Routing API. It does not invent geometry. Its intelligence lies in translating fuzzy intent into scoring weights, generating and scoring candidate routes, and iteratively reshaping via injected waypoints when no candidate scores highly enough.

The output is a structured contract a frontend can decode and render. The frontend is out of scope for this spec. Persistent per-driver preference learning, live traffic optimization, and multi-stop trip planning are also out of scope for v1, though the design must not preclude adding preference memory later.

## Glossary

- **Intent** — the qualitative goal derived from the user's free-text request; one of `scenic`, `fun`, or `blend`.
- **Weight vector** — a set of four non-negative components `{curvature, elevation, nature, street_quality}` that sum to exactly 1.0, used to combine per-axis scores into a single weighted score.
- **Fun score** — a normalized [0, 1] metric rewarding curvature (cumulative absolute heading change per km) and elevation change (cumulative gain + loss per km).
- **Scenic score** — a normalized [0, 1] metric rewarding proximity to nature (parks, forest, water) and lower-class / non-highway streets.
- **Weighted score** — the dot product of the weight vector and the four per-axis metric values for a candidate, producing a single value in [0, 1].
- **Candidate** — one full route returned by the HERE Routing API for the given origin and destination.
- **Reshaping iteration** — a re-route attempt in which the agent injects `via` waypoints into the HERE request to bias the path toward high-scoring geographic areas.
- **Reshaping threshold** — a configurable value in [0.0, 1.0] (default 0.6) above which the best candidate's weighted score is considered acceptable and reshaping stops.
- **Sporty vehicle profile** — a vehicle profile supplied by the caller with the field `type` set to `"sporty"`.
- **Single-pass request** — a request that completes with zero reshaping iterations (the best candidate's weighted score meets or exceeds the reshaping threshold on the first generation pass).

## Requirements

### Requirement 1: Intent Parsing

**User Story:** As a driver, I want to describe my desired driving experience in plain language, so that the agent understands my qualitative goal and configures route scoring accordingly.

#### Acceptance Criteria

1. WHEN the agent receives a non-empty free-text request, THE SYSTEM SHALL classify the request into exactly one intent value of `scenic`, `fun`, or `blend`, and produce a weight vector `{curvature, elevation, nature, street_quality}` whose four components are each in [0.0, 1.0] and sum to exactly 1.0.

2. IF the free-text request contains no words or phrases associated with scenic or fun vocabulary, THEN THE SYSTEM SHALL default to a `blend` intent with each weight component set to 0.25, and SHALL include a note in the `shaping.rationale` field of the response stating that no qualitative signal was detected and the blend default was applied.

3. IF the free-text request is empty or contains only whitespace, THEN THE SYSTEM SHALL reject the request with an error response indicating that a qualitative intent description is required, and SHALL NOT proceed to candidate generation.

---

### Requirement 2: Candidate Generation

**User Story:** As a driver, I want the agent to explore multiple route options from HERE, so that it has a diverse set of candidates to score and select from.

#### Acceptance Criteria

1. WHEN an origin and destination are provided, THE SYSTEM SHALL request alternative routes from the HERE Routing API with `alternatives` set to 6, `return` including `polyline`, `summary`, and `actions`, and `spans` including `streetAttributes`, `names`, and `length`.

2. WHEN the HERE Routing API returns a successful response, THE SYSTEM SHALL accept between 1 and 6 candidates per generation pass, using all candidates returned up to the maximum of 6.

3. IF the HERE Routing API returns an error or does not respond within 10 seconds, THEN THE SYSTEM SHALL return an error response to the caller indicating that route retrieval failed, and SHALL NOT return a partial or fabricated route.

---

### Requirement 3: Candidate Scoring

**User Story:** As a driver, I want each candidate route to be scored against my stated intent, so that the agent can objectively compare routes and select the best match.

#### Acceptance Criteria

1. WHEN candidates are retrieved, THE SYSTEM SHALL decode each candidate's flexible polyline and compute four per-candidate metrics: a curvature metric (cumulative absolute heading change per km), an elevation metric (cumulative gain + loss per km), a nature-proximity metric, and a street-quality metric. Each metric SHALL be normalized to [0, 1].

2. WHEN per-candidate metrics are computed, THE SYSTEM SHALL combine them into a single weighted score by computing the dot product of the weight vector (from Requirement 1) and the four metric values.

3. IF an elevation data source is unavailable when scoring a candidate, THEN THE SYSTEM SHALL set the elevation metric for that candidate to 0.5, and SHALL include a note in the `shaping.rationale` field of the response indicating that elevation data was unavailable and a neutral value was used.

4. IF a land-use data source is unavailable when scoring a candidate, THEN THE SYSTEM SHALL set the nature-proximity metric for that candidate to 0.5, and SHALL include a note in the `shaping.rationale` field of the response indicating that land-use data was unavailable and a neutral value was used.

---

### Requirement 4: Iterative Reshaping

**User Story:** As a driver, I want the agent to try to improve the route when the initial candidates are not good enough, so that I get the best possible match for my intent within a reasonable time.

#### Acceptance Criteria

1. WHEN the highest weighted score among all candidates from a generation pass is below the reshaping threshold (default 0.6, configurable in [0.0, 1.0]), THE SYSTEM SHALL perform a reshaping iteration by injecting between 1 and 3 `via` waypoints identifying the highest-scoring geographic areas near the route corridor into the HERE Routing API request, then retrieve a new set of candidates. IF no area exceeds the per-segment threshold of 0.7, THE SYSTEM SHALL still inject the 1 to 3 highest-scoring areas found, regardless of their absolute score.

2. THE SYSTEM SHALL perform at most 2 reshaping iterations per request by default, where the maximum iteration count is configurable as a positive integer.

3. WHILE reshaping iterations are in progress, THE SYSTEM SHALL retain the candidate with the highest weighted score seen across all generation passes, including the initial pass.

4. WHEN the highest weighted score meets or exceeds the reshaping threshold, THE SYSTEM SHALL stop iterating and proceed to output, even if the iteration budget has not been exhausted.

5. WHEN the iteration budget is exhausted without the threshold being met, THE SYSTEM SHALL proceed to output using the best candidate retained across all passes.

6. IF a HERE Routing API call during a reshaping iteration returns an error or does not respond within 10 seconds, THEN THE SYSTEM SHALL abandon that iteration, retain the best candidate seen so far, and proceed to output without consuming the remaining iteration budget.

---

### Requirement 5: Output Contract

**User Story:** As a frontend developer, I want the agent to return a well-defined structured response, so that I can reliably decode and render the selected route.

#### Acceptance Criteria

1. WHEN a final route is selected, THE SYSTEM SHALL return a response containing: the HERE flexible polyline passed through unmodified, the ordered list of waypoints including any injected `via` points, a route summary with total distance in meters and total duration in seconds, a `shaping` block containing the classified intent, the weight vector, the four per-axis metric scores, and a rationale string, and a list of turn-by-turn instructions derived from the HERE `actions` field.

2. THE SYSTEM SHALL pass the HERE flexible polyline through to the response unmodified, without re-encoding or truncating it.

3. THE `shaping.rationale` field SHALL contain a natural-language string of between 1 and 3 sentences explaining how the intent was classified and why the selected route scored highest.

4. IF the response object cannot be constructed due to a missing required field from the HERE API response, THEN THE SYSTEM SHALL return an error response to the caller indicating which field was absent, and SHALL NOT return a partially populated response object. The `partial_response_blocked` indicator SHALL be set to `true` when blocking is active.

---

### Requirement 6: Scoring Determinism

**User Story:** As a developer, I want geometric scoring to be computed in deterministic agent code rather than by the language model, so that the same route always produces the same score regardless of how many times it is evaluated.

#### Acceptance Criteria

1. THE SYSTEM SHALL compute curvature and elevation metrics in agent code using only the decoded polyline coordinates and elevation data as inputs, without invoking the language model for these calculations.

2. THE SYSTEM SHALL produce identical curvature and street-quality metric values for any two invocations that receive the same sequence of polyline coordinates, unconditionally. THE SYSTEM SHALL produce identical elevation and nature-proximity metric values for any two invocations that receive the same polyline coordinates AND the same external data responses. IF external data is inconsistent or unavailable, THE SYSTEM SHALL apply the neutral fallback defined in Requirement 3 rather than rejecting the scoring operation.

---

### Requirement 7: Sporty Vehicle Context

**User Story:** As a driver with a sporty vehicle, I want the agent to emphasize curves and elevation when I ask for a fun route, so that the route is better matched to my car's capabilities.

#### Acceptance Criteria

1. WHERE a vehicle profile with `type` set to `"sporty"` is supplied and the classified intent is `fun`, THE SYSTEM SHALL increase the curvature weight by 0.15 and the elevation weight by 0.15 relative to the default `fun` weights, redistributing the 0.30 reduction equally, subtracting 0.15 from each of the nature and street_quality components, such that the weight vector still sums to 1.0.

2. WHERE a vehicle profile with `type` set to `"sporty"` is supplied, THE SYSTEM SHALL NOT apply any avoidance of winding roads regardless of the classified intent.

---

### Requirement 8: Response Latency

**User Story:** As a driver, I want the agent to return a route within a predictable time, so that I am not left waiting indefinitely for a response.

#### Acceptance Criteria

1. WHEN a request completes with zero reshaping iterations, THE SYSTEM SHALL return the response within 10 seconds of receiving the request.

2. WHEN a request completes after one or more reshaping iterations up to the maximum iteration budget of 2, THE SYSTEM SHALL return the response within 25 seconds of receiving the request.

---

### Requirement 9: Credential Handling

**User Story:** As a security-conscious operator, I want the HERE API key to be stored and accessed securely, so that credentials are never exposed in code or logs.

#### Acceptance Criteria

1. THE SYSTEM SHALL retrieve the HERE API key exclusively from AgentCore Identity at runtime. THE SYSTEM SHALL NOT store the key as a plaintext value in source code, configuration files, environment variable definitions in infrastructure code, container images, test fixtures, or any other artifact that is written to disk or committed to version control.

2. THE SYSTEM SHALL NOT include the HERE API key value in any log output, trace record, error message, or response body at any log level or output stream.

---

### Requirement 10: Observability

**User Story:** As an operator, I want each request to emit a structured trace, so that I can monitor agent behavior and diagnose issues in production.

#### Acceptance Criteria

1. WHEN a request completes (successfully or with an error), THE SYSTEM SHALL emit a structured trace record to the observability output stream containing: the classified intent, the weight vector, the total number of candidates evaluated across all passes, the weighted score of each candidate, and the number of reshaping iterations performed.

2. IF a request fails before intent classification completes, THE SYSTEM SHALL still emit a trace record containing the fields that were determined before the failure, with absent fields marked as null.

---

### Requirement 11: Request Statelessness

**User Story:** As an operator, I want each request to be processed independently without relying on state from previous requests, so that the agent scales horizontally and behaves predictably.

#### Acceptance Criteria

1. THE SYSTEM SHALL process each request using only the data provided within that request, without reading or writing any per-driver or per-session state that persists between requests.

2. THE SYSTEM SHALL produce the same response for two requests that carry identical input fields, regardless of what other requests were processed between them.
