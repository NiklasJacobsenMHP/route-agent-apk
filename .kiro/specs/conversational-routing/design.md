# Design Document

## Overview

This feature adds a conversational orchestration layer in front of the Route Shaping
Agent. It turns multi-turn dialogue into exactly one routing request once the required
slots are filled, while hiding all internal terminology behind driver-facing language.
The guiding principle is asymmetric effort: the destination-only path asks nothing extra,
and only an explicitly expressed scenic/fun intent unlocks a single optional follow-up
about detour willingness.

The layer is stateful per session (slot memory) but treats the base agent as a stateless
function it calls once per resolved slot set. This keeps the base agent's statelessness
guarantee intact and leaves a clean seam for durable preference memory later.

## Architecture

```
   driver message
        │
        ▼
 ┌──────────────────────────────┐
 │ ConversationManager          │  holds SlotState for the session
 │  ├─ NLUExtractor (LLM)        │  message → {destination?, intent?, detour?}
 │  ├─ SlotState                 │  required: destination; optional: origin, intent, detour
 │  ├─ DialoguePolicy            │  decides: ask one question OR route
 │  └─ ResponsePhraser (LLM)     │  internal result → driver-facing language
 └───────────────┬──────────────┘
                 │ (only when slots resolved)
                 ▼
        RouteShapingAgent  (+ AdvisoryStage)   ← invoked exactly once
                 │
                 ▼
        ResponsePhraser  ──►  driver-facing reply (route + plain-language advisories)
```

### Turn loop

1. `NLUExtractor` parses the message into any slots it can find (destination, intent,
   detour willingness in plain language).
2. `SlotState` is updated; previously collected slots persist across turns (R4.2), and a
   changed slot overwrites the old value and marks the set dirty (R4.4).
3. `DialoguePolicy` decides the single next action:
   - destination missing → ask destination (R1.2);
   - destination present, no intent → route as **normal** (R1.1, R1.4);
   - intent present, detour not yet known and not yet asked → ask one plain-language
     detour question (R2.1); otherwise apply default detour (R2.2) and route.
   At most one question per turn (R2.4).
4. If routing, invoke the base agent once (R5.1) and pass the result to `ResponsePhraser`.

## Components and Interfaces

| Component | Type | Responsibility | Requirements |
|---|---|---|---|
| NLUExtractor | LLM call | message → partial slots (destination, intent, detour phrase) | R1, R2 |
| SlotState | code | per-session slot store with required/optional distinction | R4, R6 |
| DialoguePolicy | code | choose ask-one-question vs. route; enforce one-question cap | R1, R2, R5 |
| DetourMapper | pure code | plain-language detour phrase → base detour budget | R2.3 |
| ResponsePhraser | LLM + code | translate internal result/rationale to driver language | R3 |

### NLUExtractor

Structured LLM call returning a partial slot object. It must distinguish "no intent
expressed" (→ normal route) from "ambiguous intent" (defer to base agent's blend default).
It also extracts detour willingness as a coarse class (`quick`, `some`, `lots`, `unknown`)
rather than a number, leaving the numeric mapping to code (R2.3).

### DialoguePolicy

Deterministic decision table over `SlotState`. This is code, not the LLM, so the
ask-vs-route decision is predictable and the one-question cap (R2.4) is guaranteed.

| destination | intent | detour known? | detour already asked? | action |
|---|---|---|---|---|
| missing | — | — | — | ask destination |
| present | none | — | — | route (normal) |
| present | scenic/fun | no | no | ask detour (plain language) |
| present | scenic/fun | no | yes | route (default detour) |
| present | scenic/fun | yes | — | route |

### DetourMapper

Pure mapping from coarse class to the base agent's detour budget, e.g.
`quick → +10%`, `some → +25%`, `lots → +60%`, `unknown → default`. Never surfaced to the
driver (R2.3). Centralizes the only place plain language becomes a number.

### ResponsePhraser

Two jobs: (1) restate the base agent's rationale (which may contain internal terms) in
experiential language (R3.2, R3.3); (2) relay advisories from the
vehicle-environment-awareness layer as plain sentences (R5.3). A lint pass over the final
string asserts none of the banned internal terms appear (R3.1).

## Data Models

### SlotState

```python
@dataclass
class SlotState:
    destination: Optional[Place] = None     # required
    origin: Optional[Place] = None          # optional, may come from context
    intent: Optional[Literal["scenic","fun","blend","none"]] = None
    detour_class: Literal["quick","some","lots","unknown"] = "unknown"
    detour_asked: bool = False               # ensures the follow-up is asked at most once
    dirty: bool = True                       # set when a slot changes; gates re-route
```

### Banned-term lint list (R3.1)

`reshaping`, `weight`, `weights`, `weight vector`, `candidate`, `candidates`,
`detour budget`, `detour tolerance`, `score`, `scoring`, `threshold`, `polyline`,
`iteration`. Applied to every driver-facing string.

## Correctness Properties

1. **No-intent simplicity (R1.1, R1.4):** a message with a destination and no intent
   produces a normal route and asks zero questions.
2. **One question per turn (R2.4):** DialoguePolicy emits at most one clarifying question
   per turn, guaranteed by the decision table returning a single action.
3. **Single invocation (R5.1, R5.2):** the base agent is invoked exactly once per resolved
   slot set and never while a question is outstanding.
4. **Terminology concealment (R3.1):** every driver-facing string passes the banned-term
   lint; a failing lint blocks the response.
5. **Detour concealment (R2.3):** the numeric detour budget never appears in any
   driver-facing string; only DetourMapper sees it.
6. **Session scoping (R6):** slot state lives only for the session; base agent remains
   stateless per request.

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Destination unresolvable after one question | Re-ask once with a more specific prompt; do not route | R1.2, R4.2 |
| Intent ambiguous | Pass `blend` to base agent (its existing default); do not block | R2 |
| Detour follow-up unanswered | Apply default detour, route anyway | R2.2 |
| Banned term detected in draft reply | Re-phrase before sending; never display the raw term | R3.1 |
| Base agent returns routing error | Relay a plain-language failure ("I couldn't find a route there") without internals | R3.1 |

## Testing Strategy

- **Unit — DialoguePolicy:** exhaustively test the decision table; assert exactly one
  action per state and at most one question per turn.
- **Unit — DetourMapper:** each coarse class maps to its budget; `unknown` → default.
- **Unit — NLU extraction (mocked LLM):** "take me downtown" → destination only, normal
  route; "something fun to the coast" → intent=fun, destination set, detour unknown.
- **Property — concealment:** fuzz driver-facing outputs and assert no banned term appears;
  assert numeric detour budget never serialized to the driver.
- **Integration — single invocation:** a full multi-turn session invokes the base agent
  exactly once after slots resolve; zero invocations while questions outstanding.
- **Integration — slot change:** changing destination mid-session re-routes with the new
  value and preserves unrelated slots.
- **Integration — advisory relay:** base agent advisories surface as plain sentences with
  no internal terms.

## Future Extensions

- Durable per-driver preference memory (AgentCore Memory) injected into SlotState defaults
  — the session-scoped design leaves a clean seam (R6.3).
- Richer multi-stop dialogue (stopovers) once the customer frontend exposes them.
