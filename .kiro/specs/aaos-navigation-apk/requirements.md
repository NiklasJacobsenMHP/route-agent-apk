# Requirements Document

## Introduction

This document defines the functional and non-functional requirements for the AAOS Navigation APK — a native Android Automotive OS application built with Kotlin and Jetpack Compose. The app replicates the existing web frontend as a native navigation experience that integrates with AAOS system APIs (CarAppLibrary, instrument cluster, voice) and communicates with the AWS-hosted Route Shaping Agent for all intelligence.

## Glossary

- **AAOS**: Android Automotive OS — Android variant for in-vehicle infotainment systems
- **CarAppLibrary**: AndroidX library for building navigation apps that integrate with AAOS system surfaces (instrument cluster, notification templates)
- **AgentCore Runtime**: AWS Bedrock AgentCore hosting platform for the Route Shaping Agent
- **HERE Flexible Polyline**: An efficient encoding format for polylines used by HERE APIs
- **SSE**: Server-Sent Events — streaming response format used by the agent endpoint
- **Intent Chip**: A quick-action button (Scenic, Fun, Balanced, Comfort) for route reshaping

## Requirements

### Requirement 1: Route Request and Display

**User Story:** As a driver, I want to enter a destination and receive an AI-shaped route displayed on the map so that I can navigate with a route tailored to my driving preference.

#### Acceptance Criteria

1. WHEN the map screen loads and GPS is available, THE System SHALL auto-populate the origin field with the current device position formatted as "lat,lng" with up to 6 decimal places.
2. IF GPS is unavailable when the map screen loads, THEN THE System SHALL leave the origin field empty and allow manual entry.
3. WHEN the agent returns a successful route response after form submission, THE System SHALL decode the HERE Flexible Polyline, render it as a route line on the MapLibre map, and adjust the map viewport to fit the full route within visible bounds.
4. WHEN the route is displayed, THE System SHALL show a summary with distance formatted as meters (rounded, no decimals) for values below 1000 m and as kilometers (one decimal place for values below 100 km, rounded for values at or above 100 km) for values at or above 1000 m, and duration formatted as minutes (rounded) for values below 60 minutes and as "H h M min" for values at or above 60 minutes.
5. WHEN the route is displayed, THE System SHALL show the agent's rationale text in a container positioned below the route form, displaying the full text returned in the response's shaping.rationale field.
6. WHEN the domain model is constructed from any API response, THE System SHALL strip the internal scoring fields (weights, scores, degraded) so that none of these fields are present in the stored contract or rendered in the UI.
7. IF the agent returns an error response or the request fails, THEN THE System SHALL display a non-technical status message indicating the failure, keep all form controls usable, and preserve any previously entered origin and destination values.

### Requirement 2: Conversational Route Refinement

**User Story:** As a driver, I want to refine my route using voice, text, or quick intent chips so that I can reshape the route without re-entering my destination.

#### Acceptance Criteria

1. WHEN the system receives a valid route contract, THE system SHALL display four intent chips labeled "Scenic", "Fun", "Balanced", and "Comfort" adjacent to the text input area.
2. WHEN the driver taps an intent chip, THE system SHALL send a re-route request with the prompt "make it [selected intent label, lowercased]" reusing the last origin, destination, and vehicle type from the most recent route request.
3. WHILE a re-route request is in-flight, THE system SHALL disable all intent chips and display a loading indicator on the selected chip until the response is received or the request fails.
4. WHEN the driver submits text via the text input field, THE system SHALL send a conversational re-route request using the submitted text (maximum 500 characters) as the prompt, reusing the last origin, destination, and vehicle type.
5. WHEN the microphone button is tapped and speech is successfully recognized, THE system SHALL populate the text input field with the recognized transcript and allow the driver to review or submit it.
6. IF a conversational or chip-based re-route request fails, THEN THE system SHALL re-enable all input controls (chips, text field, microphone) and display a non-technical error indication so the driver can retry.
7. IF the driver attempts a conversational re-route but no prior origin and destination exist, THEN THE system SHALL not send the request and SHALL keep the structured route entry controls visible for the driver to provide a destination first.
8. IF speech recognition fails or produces no result, THEN THE system SHALL restore the text input to its previous content and return controls to their idle state without sending a request.

### Requirement 3: Place Autocomplete

**User Story:** As a driver, I want to search for places by name and select from suggestions so that I don't need to know exact coordinates for my destination.

#### Acceptance Criteria

1. WHEN the driver types at least 3 characters in the destination field and 300ms have elapsed since the last keystroke, THE System SHALL send an autosuggest query to the agent endpoint requesting a maximum of 5 suggestions.
2. WHEN a new character is typed before a previous autosuggest query returns, THE System SHALL cancel the in-flight query and discard its results so that only the most recent query's results are displayed.
3. IF a geographic position is available from the device, WHEN an autosuggest query is sent, THEN THE System SHALL include the current position as the "at" parameter for location-biased results.
4. WHEN the driver selects a suggestion from the dropdown, THE System SHALL populate the destination field with the place title, store the associated "lat,lng" coordinate for route submission, and close the dropdown.
5. IF the autosuggest query fails or returns zero results, THEN THE System SHALL close the dropdown without clearing the driver's typed text.
6. WHEN the dropdown is open, THE System SHALL support keyboard navigation via ArrowUp/ArrowDown to cycle through suggestions, Enter to select the highlighted suggestion, and Escape to dismiss the dropdown without altering the input value.
7. WHEN the driver's input length drops below 3 characters, THE System SHALL close the dropdown and cancel any pending query.

### Requirement 4: Vehicle Type Selection

**User Story:** As a driver, I want to select my vehicle type (Comfort or Sport) so that the route shaping adapts to my driving style.

#### Acceptance Criteria

1. THE System SHALL display exactly 2 vehicle type options: "Comfort" (mapping to `vehicle.type = "non-sporty"`) and "Sport" (mapping to `vehicle.type = "sporty"`), with exactly one option visually highlighted as selected at all times.
2. WHEN the driver selects the "Sport" option, THE System SHALL visually highlight the "Sport" option, remove the highlight from "Comfort", and include `vehicle.type = "sporty"` in the next route request.
3. WHEN the driver selects the "Comfort" option, THE System SHALL visually highlight the "Comfort" option, remove the highlight from "Sport", and include `vehicle.type = "non-sporty"` in the next route request.
4. WHEN the vehicle selector is rendered with no prior selection, THE System SHALL default to the "Comfort" option as selected and include `vehicle.type = "non-sporty"` in route requests until the driver changes the selection.
5. WHEN the driver taps the already-selected option, THE System SHALL maintain the current selection with no visual change and no subscriber notification.

### Requirement 5: Map Integration

**User Story:** As a driver, I want to see my route and current position on a native map with clear visual markers so that I can understand my journey at a glance.

#### Acceptance Criteria

1. WHEN the map renders, THE system SHALL use MapLibre Native SDK for Android (not WebView or WebGL).
2. WHEN GPS position is available and the map is displayed, THE system SHALL show the driver's current location as a marker with a repeating pulse animation cycling once every 2 seconds.
3. IF GPS position is unavailable, THEN THE system SHALL display the map without a location marker and not show an error to the driver.
4. WHEN a route is received, THE system SHALL animate the map camera to fit the entire route within the viewport with at least 60px padding, completing the animation within 1000 milliseconds.
5. IF the user prefers reduced motion, THEN THE system SHALL skip the camera animation and snap the viewport to fit the route bounds instantly.
6. WHEN a route response contains waypoints, THE system SHALL render origin, destination, and via waypoints as visually distinct markers differentiated by color, with a minimum touch-target size of 48×48 dp.
7. WHEN the system detects a change between day and night mode, THE system SHALL switch between light and dark map tile styles without requiring an activity recreation.

### Requirement 6: AAOS System Integration

**User Story:** As a driver, I want the navigation app to integrate with my vehicle's instrument cluster and comply with automotive UX standards so that I have a safe, distraction-free navigation experience.

#### Acceptance Criteria

1. WHEN the AAOS system scans for navigation apps, THE app SHALL be discoverable via CarAppService with category NAVIGATION and SHALL respond to binding within 500 milliseconds.
2. WHEN a route is active and the NavigationManager receives a route update, THE app SHALL send the next maneuver type, distance to turn in meters, and road name to the instrument cluster within 1 second of each maneuver change.
3. IF the driver clears a route or closes the app while a navigation session is active, THEN THE app SHALL call NavigationManager to remove all maneuver, distance, and road name data from the instrument cluster within 2 seconds.
4. WHILE the app is displayed on the AAOS screen, THE app SHALL render all interactive touch targets at a minimum of 76×76 dp and all primary text (headings and labels) at a minimum of 24sp.
5. WHEN the AAOS system triggers a day/night mode change, THE app SHALL update the UI theme to match the new mode within 500 milliseconds without triggering an activity recreation or navigation state loss.
6. IF the NavigationManager is unavailable or the instrument cluster connection fails, THEN THE app SHALL continue in-app navigation without interruption and SHALL suppress instrument cluster updates until the connection is restored.

### Requirement 7: Networking and API Communication

**User Story:** As a driver, I want the app to communicate reliably with the cloud agent so that route requests are processed correctly regardless of response format.

#### Acceptance Criteria

1. WHEN a route request is made, THE app SHALL send a single HTTPS POST with a JSON body to the AgentCore Runtime invocation URL configured at build time.
2. WHEN the response Content-Type header contains "text/event-stream", THE app SHALL parse the SSE stream, extract the last `data:` line payload, and deserialize it as JSON, applying a second JSON parse if the initial result is a string (double-encoded).
3. WHEN the response Content-Type header contains "application/json", THE app SHALL deserialize the response body directly as JSON.
4. IF the SSE stream completes with no `data:` lines or the JSON deserialization fails on any response format, THEN THE app SHALL display a user-facing error message indicating the route could not be loaded and SHALL NOT crash or become unresponsive.
5. IF a request receives no complete response within 30 seconds, THEN THE app SHALL abort the request, display a user-facing error message indicating a network timeout, and remain interactive so the user can re-submit.
6. IF the server returns an HTTP status code outside the 2xx range, THEN THE app SHALL treat the response as failed, display a user-facing error message indicating the request was unsuccessful, and SHALL NOT retry automatically.
7. WHEN any API request is sent, THE app SHALL attach a valid Cognito Bearer token in the Authorization header.
8. THE app SHALL enforce HTTPS for all network communication by disabling cleartext traffic in the application configuration.

### Requirement 8: Error Handling

**User Story:** As a driver, I want clear, non-technical error messages that don't block my ability to try again so that I can always recover from failures.

#### Acceptance Criteria

1. IF a network failure or timeout (no response within 30 seconds) occurs during an agent request, THEN THE System SHALL display the message "Couldn't reach the route service. Check your connection." and SHALL preserve all form inputs (origin, destination, vehicle selection, and conversational text field content).
2. WHEN the agent returns an error code, THE System SHALL map it to a user-friendly message: empty_intent → "Enter a driving preference, like scenic or fun", route_retrieval_failed → "Couldn't find a route", missing_coordinates → "Please select a destination first", intent_parse_failed → "Couldn't understand that preference. Try rephrasing."
3. IF GPS is unavailable when the app loads, THEN THE System SHALL display the origin field empty with no error indication, and autocomplete SHALL return results without geographic bias.
4. WHILE an error message is displayed, THE System SHALL keep all form inputs editable, allow the driver to dismiss the error by modifying any input field or tapping the error message, and allow re-submission of the route request.
5. WHEN an agent request fails for any reason, THE System SHALL transition from the loading state to an error state within 1 second of receiving the error, displaying the applicable error message without removing the loading indicator before the error message is visible.

### Requirement 9: State Management

**User Story:** As a driver, I want the app to behave predictably with no stale or conflicting state so that route interactions are always consistent.

#### Acceptance Criteria

1. WHEN the app process is killed and restarted, THE System SHALL initialize all state to default values with no user data read from disk, SharedPreferences, databases, or any persistent storage.
2. THE System SHALL maintain route request lifecycle state (current contract, loading flag, last origin, last destination, last vehicle) exclusively within the ViewModel, and all components that depend on route state SHALL obtain it through reactive StateFlows from that single owner.
3. WHEN the UI state is observed at any point in time, THE System SHALL be in exactly one of the following mutually exclusive states: Idle, Loading, Success, or Error — with no simultaneous combination of states possible.
4. WHILE a route request is in-flight (Loading state), IF the user attempts another route request, THEN THE System SHALL silently discard the new request without issuing an additional API call, and SHALL continue displaying the Loading state indicator until the in-flight request completes or fails within a maximum of 30 seconds.
5. IF a route request does not receive a response within 30 seconds, THEN THE System SHALL transition from Loading to Error state, reset the loading guard to allow new requests, and display an error message indicating the request timed out.

### Requirement 10: Build and Platform Configuration

**User Story:** As a developer, I want the project properly configured for AAOS development with Kotlin/Compose so that the app builds, deploys, and runs on automotive emulators and hardware.

#### Acceptance Criteria

1. WHEN the Gradle build is executed, THE Android module SHALL target compileSdk 34, minSdk 28, and targetSdk 34, and the AndroidManifest SHALL declare `android.hardware.type.automotive` as a required hardware feature and include the `CAR_LAUNCHER` category on the main activity intent filter.
2. THE project SHALL use Kotlin with Jetpack Compose for all UI code, with native MapLibre SDK for map rendering.
3. WHEN dependencies are injected, THE project SHALL use Hilt for providing repositories, API services, and ViewModels via DI modules.
4. IF a non-production build variant is selected, THEN THE build configuration SHALL resolve the agent endpoint URL from the corresponding BuildConfig field, allowing different environments (development, staging, production) without code changes.
5. WHEN the main activity is declared in the manifest, THE activity SHALL include the `android:distractionOptimized="true"` attribute, and THE application tag SHALL declare `android:hardwareAccelerated="true"` to enable GPU-accelerated map rendering.
