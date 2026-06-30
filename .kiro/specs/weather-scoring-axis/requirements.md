# Requirements Document

## Introduction

This feature adds a fifth route-scoring axis — **weather** — and a fifth user-facing
intent — **"Avoid Bad Weather"** — to the Route Shaping Agent. Today the agent scores
candidate routes on four axes (`curvature`, `elevation`, `nature`, `street_quality`),
each in [0, 1], combined via a weighted dot product whose weight vector always sums to
1.0. Drivers select an intent (Scenic, Fun, Balanced, Comfort) that biases those
weights. This feature lets a driver ask for a route that avoids bad weather, both in
free text and via a dedicated chip, and biases route selection toward areas with better
forecast conditions while respecting the existing detour limit.

The weather preference judges conditions across the whole journey and accounts for *when*
the driver will actually be at each point (later legs are evaluated against a later
forecast hour). It uses the keyless **Open-Meteo** API and degrades gracefully: if live
weather cannot be obtained, the driver still receives a valid route with the weather
preference simply having no effect.

This requirement set is written from the driver's and product perspective. The technical
mechanics (formulas, modules, weight presets, API threading) live in the design document.

### Relationship to the existing weather advisory

A separate weather *advisory* path already exists (`weather_provider.py` +
`advisory_stage.py`): it samples the selected route and emits weather *warnings* for
fun-oriented routes, keyed from AgentCore Identity. That path produces informational
warnings and does **not** influence route selection. The feature specified here is a
distinct concern — it influences *route selection and shaping*. Both paths coexist; this
spec must not change, break, or merge with the advisory path's behavior.

## Glossary

- **Scoring axis** — one of the named dimensions ([0, 1]) on which a candidate route is
  rated; combined by a weighted sum to produce the route's total score.
- **Weather axis** — the new fifth scoring axis (`weather`), where a higher value means
  *less* bad weather along the route.
- **Intent** — the driver's expressed driving preference (e.g. Scenic, Fun). The new
  intent is "Avoid Bad Weather".
- **Detour budget** — the existing limit on how much longer a shaped route may be than
  the fastest route.
- **Time-offset awareness** — judging weather at each point along the route for the time
  the driver is expected to actually be there (departure time plus travel time to that
  point), not for departure time everywhere.
- **Graceful degradation** — when live weather is unavailable, the weather axis falls
  back to a neutral value and the route request still succeeds.
- **Rationale** — the short, friendly, driver-facing explanation of the chosen route.
- **Open-Meteo** — a keyless public weather API providing current conditions and a
  short-horizon hourly forecast.

## Requirements

### Requirement 1: Express the Weather-Avoidance Preference (R-W1)

**User Story:** As a driver, I want to ask for a route that avoids bad weather — either
in my own words or with a dedicated chip — so that I can choose a drier, calmer drive.

#### Acceptance Criteria

1. WHEN a driver submits free-text expressing a desire to avoid bad weather (e.g. "keep
   me out of the rain", "I want a dry drive", "avoid the storm"), THE SYSTEM SHALL
   classify the request to the new weather-avoidance intent.

2. THE SYSTEM SHALL offer a dedicated "Avoid Bad Weather" chip alongside the existing
   Scenic, Fun, Balanced, and Comfort chips.

3. WHEN the driver selects the "Avoid Bad Weather" chip, THE SYSTEM SHALL dispatch a
   request that classifies to the weather-avoidance intent.

4. WHERE the driver's free text expresses no weather preference, THE SYSTEM SHALL NOT
   classify the request to the weather-avoidance intent.

#### Acceptance Test (R-level, user-observable)

- Submitting "keep me out of the rain" yields a route whose classified intent is the
  weather-avoidance intent (backend test). The "Avoid Bad Weather" chip appears among the
  intent chips and is tappable, and tapping it triggers a re-route (manual/observable, as
  there is no automated APK UI harness).

### Requirement 2: Weather-Aware Route Within the Detour Limit (R-W2)

**User Story:** As a driver who asked to avoid bad weather, I want the route to favor
areas with better weather while not going much further than necessary, so that I get a
calmer drive without an excessive detour.

#### Acceptance Criteria

1. WHEN the weather-avoidance preference is expressed, THE SYSTEM SHALL prefer routes
   that pass through areas with better forecast weather over routes through worse
   forecast weather.

2. THE SYSTEM SHALL keep any weather-driven detour within the existing detour budget that
   limits how much longer a route may be than the fastest route.

3. WHERE no better-weather route exists within the detour budget, THE SYSTEM SHALL return
   a valid route that still respects the detour budget.

#### Acceptance Test (R-level, user-observable)

- For a request that crosses a region of poor weather, with a clearer corridor available
  within budget, the returned route is biased toward the clearer corridor and its
  distance stays within the detour budget (backend test with mocked Open-Meteo).

### Requirement 3: Whole-Journey, Time-Aware Weather (R-W3)

**User Story:** As a driver on a longer trip, I want the weather preference to consider
the whole journey and the time I will actually reach each part, so that the route
reflects how the weather will be when I get there.

#### Acceptance Criteria

1. WHEN evaluating weather for a route, THE SYSTEM SHALL consider conditions at the
   origin, the destination, and points in between.

2. THE SYSTEM SHALL evaluate the weather at each considered point for the time the driver
   is expected to be there (departure time plus the travel time to reach that point),
   rather than evaluating all points at departure time.

3. WHERE a trip is longer, THE SYSTEM SHALL consider weather at more points along the
   route than for a shorter trip.

4. WHERE the driver does not specify a departure time, THE SYSTEM SHALL treat the
   departure time as the current server time.

#### Acceptance Test (D-level integration)

- Given a fixed route and mocked forecast, the forecast hour selected for an intermediate
  waypoint corresponds to departure time plus the cumulative travel time to that
  waypoint; a longer route produces more sampled weather points than a shorter one.

### Requirement 4: Always Return a Usable Route (R-W4)

**User Story:** As a driver, I want to always get a valid route, so that a weather-service
outage never blocks my trip.

#### Acceptance Criteria

1. IF live weather information cannot be obtained or times out, THEN THE SYSTEM SHALL
   still return a valid route.

2. WHERE live weather is unavailable, THE SYSTEM SHALL treat the weather axis as neutral
   (no positive or negative effect) for that request.

3. THE SYSTEM SHALL NOT fail, error, or reject a route request because weather data was
   unavailable.

#### Acceptance Test (R-level / D-level)

- With the weather source forced unavailable (or timing out), a weather-avoidance request
  still returns a valid route, and the route's weather axis is recorded as degraded to the
  neutral value (backend test).

### Requirement 5: Coexistence With Existing Preferences (R-W5)

**User Story:** As a driver, I want the new preference to fit naturally beside the
existing ones, so that nothing I rely on today changes.

#### Acceptance Criteria

1. THE SYSTEM SHALL behave consistently for the weather-avoidance intent in the same way
   the existing Scenic, Fun, Balanced, and Comfort intents behave (selectable, classified,
   shaped, and explained).

2. THE SYSTEM SHALL keep the existing four intents and their routing behavior unchanged.

3. THE SYSTEM SHALL preserve the existing vehicle-specific behavior that drivers rely on
   today (the sporty profile adjustment for fun routes).

4. THE SYSTEM SHALL combine all scoring axes such that the weight vector remains valid
   (non-negative components that sum to 1.0) for every intent, including the new one.

#### Acceptance Test (I-level / D-level)

- The full backend test suite passes with the four existing intents behaving as before;
  the sporty-adjusted weight vector remains valid; all intent presets produce valid weight
  vectors.

### Requirement 6: Clear, Friendly Explanation (R-W6)

**User Story:** As a driver, I want the route explanation to reflect that I asked to avoid
bad weather, so that the response feels relevant — without technical jargon.

#### Acceptance Criteria

1. WHEN the weather-avoidance intent is selected, THE SYSTEM SHALL produce a short
   driver-facing rationale that reflects the weather-avoidance preference.

2. THE SYSTEM SHALL NOT expose internal scores, weights, or other technical details in the
   rationale or anywhere in the driver-facing UI.

#### Acceptance Test (R-level, observable)

- A weather-avoidance request returns a rationale that reads as avoiding bad weather /
  seeking better conditions, and contains no scores, weights, or technical terms.

### Requirement 7: Consistent, Repeatable Results (R-W7)

**User Story:** As a driver, I want the same request under the same weather to give the
same route, so that the system feels predictable.

#### Acceptance Criteria

1. WHEN the same request is made under the same weather conditions, THE SYSTEM SHALL
   produce the same route.

2. THE SYSTEM SHALL compute the weather axis as a deterministic function of a given
   weather snapshot (the same snapshot always yields the same weather score).

#### Acceptance Test (I-level)

- For a fixed weather snapshot, the weather score is identical across repeated computations
  (determinism test, consistent with the existing scoring-determinism property).

### Requirement 8: No New Data Retained (R-W8)

**User Story:** As a driver, I want this feature to not collect or keep new personal data,
so that my privacy posture is unchanged.

#### Acceptance Criteria

1. THE SYSTEM SHALL NOT introduce any new persisted state or new personal-data collection
   beyond what the app already does.

2. THE SYSTEM SHALL fetch weather per request and SHALL NOT retain weather data between
   requests.

3. THE SYSTEM SHALL query the weather source without any API key or credential, keeping it
   separate from the existing keyed paths.

#### Acceptance Test (D-level / I-level)

- The weather scoring path holds no module-level or cross-request state; the Open-Meteo
  client is invoked with no credential and stores nothing between requests.
