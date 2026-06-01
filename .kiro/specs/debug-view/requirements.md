# Requirements Document

## Introduction

This feature repurposes the existing frontend as a "debug view" for testing and
simulating scenarios that are otherwise hard to reproduce on demand: the user's location,
weather conditions, and vehicle data (engine/tire temperatures, ambient temperature). It
exposes the full routing contract — including internal fields the customer frontend hides —
so a developer can verify agent behavior end to end. It complements the customer frontend;
the two are separate surfaces and this spec does not modify the customer frontend.

The debug view's purpose is observability and controllability: inject simulated inputs,
inspect everything the agent returned, and reproduce edge cases (cold tires, rain on a fun
route, missing telemetry, advisory fallbacks). Simulated inputs are clearly marked as
simulated and never silently treated as real.

## Glossary

- **Debug view** — the existing frontend, extended with simulation and inspection controls.
- **Simulation override** — a developer-supplied value that replaces a real input
  (location, weather, vehicle telemetry) for the next routing request.
- **Override badge** — a clear visual indicator showing which inputs are currently
  simulated rather than real.
- **Inspector** — a panel exposing the complete routing contract, including internal
  fields (scores, weights, iterations, advisories, flags) hidden from customers.
- **Scenario preset** — a saved bundle of simulation overrides that reproduces a known test
  case in one action.

## Requirements

### Requirement 1: Location Simulation

**User Story:** As a developer, I want to set a simulated current location, so that I can
test routing from places I'm not physically at.

#### Acceptance Criteria

1. THE SYSTEM SHALL allow setting a simulated origin location (coordinates or a place
   lookup) that overrides the detected location for subsequent routing requests.

2. WHEN a simulated location is active, THE SYSTEM SHALL display an override badge
   indicating the location is simulated.

3. WHEN the developer clears the simulated location, THE SYSTEM SHALL revert to the real
   detected/supplied location.

### Requirement 2: Weather Simulation

**User Story:** As a developer, I want to simulate weather conditions, so that I can verify
weather advisories without waiting for real weather.

#### Acceptance Criteria

1. THE SYSTEM SHALL allow injecting simulated weather conditions (by risk category and an
   affected portion of the route) that the agent's weather check will observe for the next
   request.

2. WHEN simulated weather is active, THE SYSTEM SHALL display an override badge and SHALL
   visibly distinguish simulated weather from real data.

3. WHEN the developer disables weather simulation, THE SYSTEM SHALL immediately revert to
   the real weather source (or to `weather_checked=false` if none is configured). There
   SHALL be no intermediate state between disabling simulation and using real weather data.

### Requirement 3: Vehicle Telemetry Simulation

**User Story:** As a developer, I want to set engine, tire, and ambient temperatures, so
that I can test cold warnings and warm-up behavior.

#### Acceptance Criteria

1. THE SYSTEM SHALL allow setting simulated vehicle telemetry: engine temperature, tire
   temperature, and ambient temperature.

2. THE SYSTEM SHALL allow representing the absence of telemetry entirely, so that the
   `thermal_checked=false` path can be tested.

3. WHEN simulated telemetry is active, THE SYSTEM SHALL include it in the routing request
   and display an override badge.

4. WHEN the developer clears simulated telemetry, THE SYSTEM SHALL send no telemetry (or
   real telemetry if a real source exists).

### Requirement 4: Contract Inspector

**User Story:** As a developer, I want to see everything the agent returned, so that I can
verify scoring, advisories, and flags.

#### Acceptance Criteria

1. THE SYSTEM SHALL display an inspector exposing the full routing contract, including
   internal fields hidden from the customer frontend: per-axis scores, weights, intent,
   `assumed_default`, iteration count, `degraded`, advisories, and the `*_checked` flags.

2. THE SYSTEM SHALL render the map and the inspector as independent panels with separate
   visibility states. The map SHALL remain visible regardless of whether the inspector is
   open, collapsed, or hidden. The inspector MAY be collapsed or dismissed without
   affecting the map. WHEN a route render payload is available, THE SYSTEM SHALL draw the
   route on the map including injected via and stopover waypoints as distinct markers,
   whether or not the inspector is currently visible. WHERE the viewport is too narrow to
   display both panels simultaneously, THE SYSTEM SHALL stack them vertically with
   independent collapse controls for each, and SHALL default to the map visible and the
   inspector collapsed.

3. WHERE the map fails to load due to a network error, API unavailability, or tile load
   failure, THE SYSTEM SHALL display a developer-facing error state in the map panel
   describing the failure, and SHALL continue to render the inspector with the full
   contract. The map failure SHALL NOT suppress, hide, or disable the inspector or any of
   its fields. WHERE both the map and a routing error occur simultaneously, the inspector
   SHALL display the structured routing error and the map panel SHALL display its load
   failure state independently.

4. WHEN a request fails, THE SYSTEM SHALL display the structured error returned by the
   agent in full, without hiding internal detail.

5. THE SYSTEM SHALL clearly separate inspector (developer) content from any
   customer-facing presentation so the two are not confused.

### Requirement 5: Scenario Presets

**User Story:** As a developer, I want to save and replay scenario bundles, so that I can
reproduce edge cases quickly.

#### Acceptance Criteria

1. THE SYSTEM SHALL allow assembling a scenario preset from the current simulation
   overrides (location, weather, telemetry) plus the routing inputs.

2. WHEN a scenario preset is applied, THE SYSTEM SHALL set all its overrides in one action
   and indicate which inputs are now simulated.

3. THE SYSTEM SHALL provide a small set of built-in presets covering common edge cases
   (e.g. cold tires on a fun route, rain on a fun route, missing telemetry, non-fun route
   with overrides ignored).

4. THE SYSTEM SHALL keep scenario presets in-memory for the session; durable storage is out
   of scope this version.

### Requirement 6: Simulation Integrity

**User Story:** As a developer, I want simulated inputs to be unmistakable and isolated, so
that I never confuse a simulated run for a real one.

#### Acceptance Criteria

1. THE SYSTEM SHALL never treat a simulation override as real data without a visible
   override badge present for that input.

2. WHEN any override is active, THE SYSTEM SHALL display a persistent global indicator that
   the current session contains simulated inputs. The indicator SHALL appear at the moment
   any override begins being set, before the store confirms the value. The indicator SHALL
   remain visible throughout any clear-all operation and SHALL be removed only after all
   overrides have been fully cleared from the store and simulation mode is confirmed
   inactive. WHERE clearing overrides involves asynchronous operations, the indicator SHALL
   persist until all such operations have completed and the store is confirmed empty.

3. THE SYSTEM SHALL apply overrides exclusively when simulation mode is active. Simulation
   mode SHALL be activated automatically when any override is set and SHALL be deactivated
   automatically when all overrides are cleared via the clear-all action. THE SYSTEM SHALL
   NOT apply any override to a routing request while simulation mode is inactive, even if
   an override value is present in the store. WHEN simulation mode is inactive, all routing
   requests SHALL use only real inputs. The relationship between override state and
   simulation mode SHALL be deterministic: at least one active override implies simulation
   mode is on; no active overrides implies simulation mode is off.

4. THE SYSTEM SHALL apply overrides only to the routing requests it issues and SHALL NOT
   alter the agent's internal logic; overrides are inputs, not behavior changes.

5. THE SYSTEM SHALL allow clearing all overrides at once to return to a fully real
   configuration.
