# Implementation Plan: Conversational Routing

## Overview

Ordered plan for the dialogue layer that turns conversation into a single routing request
while concealing internal terminology. Wraps the `route-shaping-agent` and
`vehicle-environment-awareness` specs; does not modify their internals.

## Task Dependency Graph

```json
{
  "waves": [
    {"wave": 1, "tasks": ["1.1"], "description": "SlotState and session store"},
    {"wave": 2, "tasks": ["2.1", "2.2"], "description": "NLU extractor and detour mapper (parallel)", "dependsOn": ["1.1"]},
    {"wave": 3, "tasks": ["3.1"], "description": "DialoguePolicy decision table", "dependsOn": ["2.1", "2.2"]},
    {"wave": 4, "tasks": ["4.1"], "description": "Single-invocation routing bridge", "dependsOn": ["3.1"]},
    {"wave": 5, "tasks": ["5.1"], "description": "ResponsePhraser + banned-term lint", "dependsOn": ["4.1"]},
    {"wave": 6, "tasks": ["6.1", "6.2"], "description": "Concealment and integration tests", "dependsOn": ["5.1"]}
  ]
}
```

## Tasks

### Phase 1 — Session State

- [x] 1.1 Implement `SlotState` and a session-scoped store: destination (required), origin, intent, `detour_class`, `detour_asked`, `dirty`. Slots persist across turns within a session and are discarded on session end/reset. Confirm no persistence beyond the session.
  - _Requirements: R4.1, R4.2, R6.1, R6.2 — Design: Data Models / SlotState_

### Phase 2 — Extraction and Mapping

- [x] 2.1 Implement `NLUExtractor` as a structured LLM call: message → partial slots (destination, intent ∈ {scenic, fun, blend, none}, detour class ∈ {quick, some, lots, unknown}). Must distinguish "no intent expressed" from "ambiguous intent". Unit-test (mocked LLM): destination-only message, fun-intent message, intent-without-detour message.
  - _Requirements: R1.1, R2.1 — Design: Components and Interfaces / NLUExtractor_

- [x] 2.2 Implement `DetourMapper` as a pure function: coarse class → base detour budget (`quick`→+10%, `some`→+25%, `lots`→+60%, `unknown`→default). Unit-test each mapping. This is the only place plain language becomes a number.
  - _Requirements: R2.3 — Design: Components and Interfaces / DetourMapper_

### Phase 3 — Dialogue Control

- [x] 3.1 Implement `DialoguePolicy` as a deterministic decision table over `SlotState`: missing destination → ask destination; destination + no intent → route normal; destination + intent + detour unknown + not asked → ask detour; otherwise route. Enforce at most one question per turn. Handle slot changes (re-route with updated set, preserving other slots). Exhaustively unit-test the table.
  - _Requirements: R1.1, R1.2, R1.4, R2.1, R2.2, R2.4, R4.3, R4.4 — Design: Components and Interfaces / DialoguePolicy_

### Phase 4 — Routing Bridge

- [x] 4.1 Implement the bridge that invokes the base routing agent exactly once per resolved slot set, never while a clarifying question is outstanding. Map collected slots (destination, origin, intent, detour budget) into the base agent request. Capture advisories from the response for relay.
  - _Requirements: R5.1, R5.2, R5.3 — Design: Correctness Properties / Property 3_

### Phase 5 — Driver-Facing Language

- [x] 5.1 Implement `ResponsePhraser`: restate the base agent rationale and advisories in experiential, driver-facing language; relay weather/cold advisories as plain sentences. Add a banned-term lint pass over every driver-facing string (`reshaping`, `weight(s)`, `candidate(s)`, `detour budget/tolerance`, `score/scoring`, `threshold`, `polyline`, `iteration`); a failing lint blocks the response and triggers a re-phrase.
  - _Requirements: R3.1, R3.2, R3.3, R5.3 — Design: Components and Interfaces / ResponsePhraser, Correctness Properties / Property 4_

### Phase 6 — Verification

- [x] 6.1 Concealment tests: fuzz driver-facing outputs and assert no banned term appears; assert the numeric detour budget is never serialized into a driver-facing string.
  - _Requirements: R2.3, R3.1 — Design: Correctness Properties / Properties 4, 5_

- [x] 6.2 Integration tests: a full multi-turn session invokes the base agent exactly once after slots resolve and zero times while questions are outstanding; destination-only message yields a normal route with no extra questions; changing destination mid-session re-routes preserving other slots; advisories surface in plain language.
  - _Requirements: R1.1, R1.4, R4.4, R5.1, R5.2, R5.3 — Design: Correctness Properties / Properties 1, 3, 6_

## Notes

- **Asymmetric effort is the core UX rule:** no intent → ask nothing extra; intent →
  at most one plain-language follow-up. DialoguePolicy (Task 3.1) is where this lives.
- **Concealment is enforced, not hoped for:** the banned-term lint (Task 5.1) is a hard
  gate, not a guideline — internal vocabulary must never reach the driver.
- **Base agent stays stateless:** all conversation state lives in this layer (Task 1.1),
  preserving the base agent's per-request statelessness and leaving room for durable
  preference memory later.
