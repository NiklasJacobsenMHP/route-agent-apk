# Requirements Document

## Introduction

This feature adds a conversational layer over the Route Shaping Agent so a driver can
reach a route purely through natural dialogue — stating a destination and, optionally, a
driving mood — without ever touching explicit controls or encountering internal terms
like "reshaping," "weight vector," or "detour tolerance." The agent asks at most the
follow-up questions it needs, fills in safe defaults for anything unspecified, and only
then routes.

The key behavioral rules: if the driver expresses no driving intent, the agent simply
computes a normal (fastest) route — it does not interrogate them. If the driver does
express an intent (scenic/fun), and only then, the agent may ask a single natural
follow-up about how far out of the way they're willing to go, phrased in plain language
rather than as a "detour tolerance" parameter.

This feature wraps and orchestrates the existing `route-shaping-agent` and
`vehicle-environment-awareness` specs. It does not change their internal scoring; it
governs how a conversation is turned into a single routing request. The frontend that
renders this conversation is out of scope here.

## Glossary

- **Conversation turn** — one user message plus the agent's response within a session.
- **Routing intent** — the qualitative driving goal expressed in dialogue, mapped to the
  base agent's intent (`scenic`, `fun`, `blend`, or none).
- **Normal route** — the base agent invoked with no qualitative shaping (fastest/default
  route), used when no intent is expressed.
- **Detour willingness** — the driver's tolerance for a longer route, expressed in plain
  language ("a little longer is fine", "keep it quick", "I've got all afternoon") and
  mapped internally to the base agent's detour budget. The user never sees the term.
- **Slot** — a piece of information the agent needs to route: destination (required),
  origin (required, may come from context), intent (optional), detour willingness
  (optional, only relevant if intent is expressed).
- **Slot filling** — the process of collecting required slots and any relevant optional
  slots through dialogue before issuing a routing request.
- **Clarifying question** — a single-purpose question the agent asks to fill exactly one
  missing slot.

## Requirements

### Requirement 1: Destination-Only Conversational Routing

**User Story:** As a driver, I want to just say where I want to go and get a route, so
that the simple case stays simple.

#### Acceptance Criteria

1. WHEN the driver's message contains a destination and expresses no driving intent, THE
   SYSTEM SHALL compute a normal route to that destination without asking any further
   questions.

2. IF the driver's message expresses no destination and no usable destination exists in
   conversation context, THEN THE SYSTEM SHALL ask a single clarifying question for the
   destination and SHALL NOT issue a routing request until it is provided.

3. WHERE an origin is not stated but is available from conversation context or supplied
   location, THE SYSTEM SHALL use it without asking.

4. WHEN a driver requests a destination but no origin is available from conversation
   context or supplied location, THE SYSTEM SHALL require an available origin before
   providing a route and SHALL ask a single clarifying question for the origin.

5. THE SYSTEM SHALL NOT ask about driving intent or detour willingness when no intent was
   expressed by the driver.

### Requirement 2: Intent-Driven Follow-Up

**User Story:** As a driver who wants a scenic or fun drive, I want the agent to ask just
enough to tailor the route, so that I get a fitting route without a form.

#### Acceptance Criteria

1. WHEN the driver expresses a scenic or fun intent, THE SYSTEM SHALL map it to the base
   agent's intent and MAY ask at most one clarifying question about detour willingness,
   phrased in plain language.

2. IF the driver expresses an intent but no detour willingness and does not answer a
   detour follow-up (or none is asked), THEN THE SYSTEM SHALL apply a default detour
   willingness and proceed to route.

3. WHEN the driver expresses detour willingness in plain language, THE SYSTEM SHALL map it
   to the base agent's detour budget internally and SHALL NOT surface the numeric budget
   or the term "detour tolerance" to the driver.

4. THE SYSTEM SHALL ask no more than one clarifying question per conversation turn.

### Requirement 3: Terminology Concealment

**User Story:** As a driver, I want the assistant to talk like a navigator, not expose
its internals, so that the experience feels polished.

#### Acceptance Criteria

1. THE SYSTEM SHALL NOT include internal terms ("reshaping," "weight vector," "candidate,"
   "detour budget," "score," "threshold") in any message shown to the driver.

2. WHEN explaining a chosen route, THE SYSTEM SHALL describe it in experiential terms
   (e.g. "I found a windier road through the hills, about ten minutes longer") rather than
   in terms of internal metrics.

3. WHERE the base agent returns a rationale containing internal terms, THE SYSTEM SHALL
   restate it in driver-facing language before display.

### Requirement 4: Slot Filling and Defaults

**User Story:** As a driver, I want the agent to fill in sensible defaults for anything I
don't specify, so that I'm never blocked by an unanswered question.

#### Acceptance Criteria

1. THE SYSTEM SHALL treat destination as the only hard-required slot; all other slots
   SHALL have defaults.

2. WHEN a required slot is missing, THE SYSTEM SHALL ask one clarifying question for it
   and SHALL retain previously collected slots across turns within the session.

3. WHEN all required slots are filled, THE SYSTEM SHALL issue exactly one routing request
   to the base agent using the collected slots and defaults for the rest.

4. IF the driver changes a previously provided slot in a later turn (e.g. a new
   destination), THEN THE SYSTEM SHALL update that slot and re-route using the updated set.

### Requirement 5: Single Routing Request per Resolved Conversation

**User Story:** As an operator, I want each resolved conversation to map to one routing
request, so that behavior is predictable and costs are controlled.

#### Acceptance Criteria

1. WHEN slot filling completes, THE SYSTEM SHALL invoke the base routing agent exactly
   once per resolved set of slots.

2. WHILE clarifying questions are outstanding, THE SYSTEM SHALL NOT invoke the base
   routing agent.

3. WHEN the base agent is invoked and returns a successful response containing one or more
   advisories, THE SYSTEM SHALL relay them to the driver in plain language as part of the
   conversational response for that turn. WHERE the base agent was not invoked in a given
   turn, or where the invocation returned an error, THE SYSTEM SHALL NOT attempt to relay
   advisories.

### Requirement 6: Session Scope and Statelessness Boundary

**User Story:** As an operator, I want conversation state scoped to the session and not
leaked across drivers, so that the system stays predictable and private.

#### Acceptance Criteria

1. THE SYSTEM SHALL maintain slot state only for the duration of a conversation session
   and SHALL NOT persist it beyond the session in this version.

2. WHEN a session ends for any reason — including explicit user reset, inactivity timeout,
   or system shutdown — THE SYSTEM SHALL discard all collected slots for that session. THE
   SYSTEM SHALL NOT preserve slot data in anticipation of a reconnection. A returning
   driver starts a new session with no prior slots.

3. THE base routing agent SHALL remain stateless per request; conversation state SHALL be
   held in the conversational layer only, leaving room to add durable preference memory
   later without changing the base agent.
