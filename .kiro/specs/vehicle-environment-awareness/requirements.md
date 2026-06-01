# Requirements Document

## Introduction

This feature extends the Route Shaping Agent with awareness of conditions that affect
whether a "fun" route is advisable: weather along the route, and the vehicle's thermal
readiness (tire and engine temperature). When a fun-oriented route is requested, the
agent checks these conditions and surfaces warnings so the driver can make an informed
choice. The agent does not refuse or silently alter the route on these grounds — it
informs.

A stretch capability is also specified: estimating how long the vehicle needs to reach
operating temperature and proposing a waypoint on the route beyond which fun-oriented
driving begins. This is explicitly optional and isolated so it can be deferred without
affecting the core warnings.

This feature builds on the existing `route-shaping-agent` spec. It does not change the
scoring model or the reshaping loop; it adds advisory checks and warning fields to the
output contract. The frontend rendering of warnings is out of scope here and is covered
by the frontend specs.

## Glossary

- **Fun-oriented route** — any selected route whose classified intent is `fun` or whose
  `blend` weights place curvature + elevation above 0.5 combined.
- **Weather advisory** — a structured warning indicating that weather conditions along
  the route may reduce grip or visibility relevant to spirited driving (e.g. rain, snow,
  ice, high wind, fog).
- **Thermal readiness** — whether the vehicle's tire and engine temperatures are at or
  above configured operating thresholds.
- **Cold warning** — a structured warning indicating that one or more monitored
  temperatures are below the operating threshold.
- **Operating threshold** — a configurable per-metric temperature (engine, tire) at or
  above which the vehicle is considered thermally ready.
- **Vehicle telemetry** — the input block carrying current engine temperature, tire
  temperature(s), and optionally ambient temperature, supplied by the caller.
- **Warm-up estimate** — an estimated duration, in seconds, for the coldest monitored
  metric to reach its operating threshold (stretch capability).
- **Warm-up waypoint** — a point on the route, derived from the warm-up estimate, beyond
  which fun-oriented shaping is intended to apply (stretch capability).

## Requirements

### Requirement 1: Weather Advisory for Fun-Oriented Routes

**User Story:** As a driver requesting a fun route, I want to be warned when weather
along the way could make spirited driving risky, so that I can decide whether to
proceed.

#### Acceptance Criteria

1. WHEN the selected route is fun-oriented, THE SYSTEM SHALL retrieve weather conditions
   sampled along the route polyline and evaluate them against configured risk categories
   (precipitation, snow/ice, reduced visibility, high wind).

2. IF any sampled point along a fun-oriented route reports a condition in a configured
   risk category, THEN THE SYSTEM SHALL include a weather advisory in the response
   identifying the category and the approximate affected portion of the route.

3. WHERE the selected route is not fun-oriented, THE SYSTEM SHALL NOT perform a weather
   check and SHALL NOT include a weather advisory.

4. IF the weather data source is unavailable or does not respond within a configured
   timeout, THEN THE SYSTEM SHALL omit the weather advisory, set a `weather_checked`
   flag to false in the response, and SHALL NOT fail the routing request.

5. THE SYSTEM SHALL NOT alter route scoring, candidate selection, or reshaping based on
   weather conditions; the advisory is informational only.

### Requirement 2: Thermal Readiness Warning

**User Story:** As a driver, I want to be warned when my car's tires or engine are too
cold for spirited driving, so that I avoid pushing a cold vehicle.

#### Acceptance Criteria

1. WHEN vehicle telemetry is supplied and the selected route is fun-oriented, THE SYSTEM
   SHALL compare each monitored temperature (engine, tire) against its operating
   threshold.

2. IF any monitored temperature is below its operating threshold, THEN THE SYSTEM SHALL
   include a cold warning in the response naming each metric that is below threshold and
   its current value.

3. WHERE vehicle telemetry is not supplied, THE SYSTEM SHALL omit the cold warning, set a
   `thermal_checked` flag to false, and SHALL NOT fail the routing request.

4. WHERE the selected route is not fun-oriented, THE SYSTEM SHALL NOT include a cold
   warning even if telemetry is supplied.

5. THE SYSTEM SHALL NOT alter route scoring, candidate selection, or reshaping based on
   thermal readiness; the warning is informational only.

### Requirement 3: Warning Output Contract

**User Story:** As a frontend developer, I want warnings delivered in a predictable
structure, so that I can render them consistently.

#### Acceptance Criteria

1. WHEN any advisory or warning is produced, THE SYSTEM SHALL include an `advisories`
   block in the response containing a list of advisory objects, each with a `type`
   (`weather` or `cold`), a `severity` (`info`, `caution`, `warning`), a human-readable
   `message`, and an optional `affected_segment` describing the route portion concerned.

2. THE SYSTEM SHALL include the `weather_checked` and `thermal_checked` boolean flags in
   the response regardless of whether any advisory was produced.

3. WHERE no advisories are produced, THE SYSTEM SHALL include an empty `advisories` list
   rather than omitting the field.

4. THE advisories block SHALL be additive to the existing route-shaping output contract
   and SHALL NOT remove or rename any existing field.

### Requirement 4: Warm-Up Waypoint (Stretch)

**User Story:** As a driver starting with a cold car, I want the route to ease me in and
begin the fun part once the car is warm, so that the experience matches the car's
readiness. (This requirement is optional and may be deferred.)

#### Acceptance Criteria

1. WHERE the warm-up capability is enabled by configuration AND vehicle telemetry is
   supplied AND a cold warning would be produced, THE SYSTEM SHALL compute a warm-up
   estimate for the coldest monitored metric using a configured warm-up model.

2. WHEN a warm-up estimate is computed, THE SYSTEM SHALL derive a warm-up waypoint
   located at the point along the route reached after the estimated warm-up duration at
   the route's projected speeds, and SHALL include it in the response as an annotation.

3. WHERE the warm-up capability is disabled, THE SYSTEM SHALL NOT compute a warm-up
   estimate or waypoint, and all other requirements SHALL behave unchanged.

4. THE warm-up waypoint SHALL be advisory metadata only in this version and SHALL NOT by
   itself trigger a reshaping pass or change candidate selection.

### Requirement 5: Configuration and Safety Defaults

**User Story:** As an operator, I want the new checks to be configurable and to fail
safe, so that they never block a route from being returned.

#### Acceptance Criteria

1. THE SYSTEM SHALL expose configurable values for: weather sample spacing, weather data
   source timeout, the set of weather risk categories, engine and tire operating
   thresholds, the warm-up capability enable flag, and warm-up model parameters.

2. IF any advisory check fails for any reason, THEN THE SYSTEM SHALL still return a valid
   routing response with the relevant `*_checked` flag set to false.

3. THE SYSTEM SHALL retrieve any external weather API credential exclusively from
   AgentCore Identity and SHALL NOT include it in source, configuration, logs, traces, or
   responses, consistent with the credential handling requirement of the base agent.
