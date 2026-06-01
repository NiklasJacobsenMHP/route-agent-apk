# Design Document

## Overview

The customer page is refreshed across typography, color, layout, and component
content. The design leans on the existing token architecture in `theme.css`:
nearly all component CSS consumes `var(--token)` values, so retheming (colors,
radii, fonts) is achieved primarily by changing tokens, with a small number of
hardcoded values updated by hand. Structural/usability changes are made in the
component JS (AgentControls, IntentSuggestionsBar), the wiring (`main.js`), and the
layout CSS (`app-shell.css` plus per-component CSS).

No functionality is removed. The conversational assistant, autocomplete, vehicle
selection, stopovers, summary/status, and reshape chips all remain.

## Architecture

Token-driven theming (unchanged architecture):

1. **Font family tokens** — `--font-display`, `--font-body`.
2. **Text shorthand tokens** — `--text-display-*`, `--text-body-*`.
3. **Color tokens** — base/surface/accent/text/border/feedback.
4. **Radius tokens** — `--radius-sm|md|lg`.

Components reference these via `var()`. The few hardcoded values that bypass tokens
(the amber route line in `MapView.js`/`mapAdapter.js`, the amber marker shadows in
`map-view.css`, the dark casing color) are updated to the new accent.

Layout architecture: `AppShell` keeps its three regions (`map`, `options`,
`controls`) and DOM order — those are pinned by integration tests — but the grid is
re-laid-out so the map is always the dominant element and the controls form a single
right-hand panel. The vehicle selector is mounted into the controls flow (via
`main.js`) so the `options` region is no longer a detached panel.

## Components and Interfaces

### 1. `theme.css` — tokens

**Color (light + indigo):**
```css
--color-base:            #eceef6;   /* page backdrop behind panels */
--color-surface:         #ffffff;   /* primary panel surface */
--color-surface-raised:  #ffffff;   /* inputs/cards */
--color-surface-overlay: #f6f6fb;   /* hover / subtle fills */

--color-accent:          #4f46e5;   /* indigo */
--color-accent-muted:    #4338ca;   /* indigo hover/active */
--color-accent-glow:     rgba(79, 70, 229, 0.12);

--color-text-primary:    #1b1830;   /* near-black indigo-slate (AA on white) */
--color-text-secondary:  #4a4f63;
--color-text-muted:      #777c91;

--color-border:          #dedef0;
--color-border-subtle:   #ececf4;

--color-error:           #dc2626;
--color-error-surface:   rgba(220, 38, 38, 0.08);
```
(The palette went teal → indigo after review; teal read poorly and the original
white route casing washed out on the basemap.)

**Radii:** `--radius-sm`, `--radius-md`, `--radius-lg` all become `0`.

**Fonts:**
```css
--font-display: 'DM Sans', 'Avenir Next', sans-serif;
--font-body:    'DM Sans', 'Avenir Next', sans-serif;
```
The `--text-display-lg` weight stays 700 (DM Sans 700 is loaded).

### 2. `customer.html` — fonts link

```html
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700&display=swap" rel="stylesheet" />
```
Playfair Display is removed; DM Sans gains weight 700.

### 3. `MapView.js` / `mapAdapter.js` / `map-view.css` — always-visible map + teal route

- The route color passed to `drawRoute` becomes the indigo accent `#4f46e5`; the
  `mapAdapter` default color matches. The casing is a soft translucent dark halo
  (`#1b1830` at ~0.22 opacity, slightly wider than the line) — a white casing
  washed out on the pale basemap.
- `map-view.css` empty-state: remove the opaque full-bleed background. The empty
  state becomes a small, semi-transparent hint pill anchored near the top of the
  map (or is hidden entirely), so the map tiles are always visible. Marker shadow
  colors switch from amber rgba to teal rgba (or `var(--color-accent-glow)`).

### 4. `AgentControls.js` — remove suggested prompts

- `DEFAULT_PROMPTS` is removed; the component no longer renders a `promptsRow` of
  suggestion chips. The free-text input, mic button, send button, and reply surface
  remain.
- The intent-suggestions slot (the `intentSuggestionsContainer`) remains; it is
  shown/hidden by route state. `showIntentSuggestions()` / `hideIntentSuggestions()`
  now simply toggle the intent slot's visibility (there is no prompts row to swap
  with). A short "Ask the assistant" label marks the input as a secondary tool.
- A **reasoning box** sits directly under the input (`showReasoning(text)` /
  `clearReasoning()`). `RouteController` reads `data.shaping.rationale` from the
  response and calls `showReasoning` on success, clearing it on error/empty/new
  route. Only the prose rationale crosses over — scoring fields stay hidden (R6.4).

### 5b. Vehicle selector relocation

`CarSelector` is removed from the customer `main.js` flow; the customer routes with
a default `non-sporty` profile. It is mounted instead in the debug view's override
panel, with its selection stored on the `OverrideStore` (`setVehicle`/`getVehicle`)
and merged into debug request payloads by `mergeOverrides` (applied whenever set,
but not listed as a toggled override).

### 5. `IntentSuggestionsBar.js` — friendly label

- The group label changes from "Reshape route" to "Make it…".
- The `blend` chip's display text changes to "Balanced" (the intent keyword sent to
  the backend stays `blend`); the others read "Scenic", "Fun", "Comfort", so the
  bar reads "Make it scenic / fun / balanced / comfort".

### 6. `app-shell.css` + `main.js` — consolidated layout

- Wide screens (`min-width: 960px`): two columns — map (flexible, full height,
  always visible) and a single right control column (`~380px`). The `controls`
  region is the control column; the `options` region collapses when empty
  (`:empty { display: none }`) since the vehicle selector now lives in the controls
  flow.
- Narrow screens: stacked — map on top (fixed share of viewport, always visible),
  controls below.
- `main.js` mount order inside `controls`: a panel header/title, MainControls
  (route form), CarSelector (vehicle), summary + status, then AgentControls
  (assistant). CarSelector is mounted into `controls` instead of `options`.
- Section headings (small, uppercase, muted) delineate "Plan", "Vehicle", and "Ask
  the assistant" so the panel reads as one ordered flow.

### 7. Per-component CSS — light theme + square corners

Because components consume tokens, most updates are automatic. Manual touch-ups:
- `agent-controls.css`: drop the now-unused `.agent-controls__prompts` /
  `__prompt-btn` rules; ensure the input/mic/send read well on the light surface;
  style the secondary "assistant" label/divider.
- `car-selector.css`: tighten to a compact inline toggle suited to the panel flow.
- `autocomplete-dropdown.css`: lighten the shadow (was `rgba(0,0,0,0.55)` for dark);
  square corners.
- `intent-suggestions.css`: square chips (remove the `999px` pill radius).

## Data Models

No data model changes. All edits are presentation (CSS tokens, HTML link, DOM
structure/labels) plus the `blend → "Balanced"` display mapping (no change to the
keyword sent to the backend).

## Error Handling

- Font load failure falls back to the sans-serif stack (browser default).
- The map's empty-state/hint is purely presentational; route errors continue to use
  the existing `route-status--error` surface.
- Removing suggested prompts cannot fail at runtime; the assistant input path is
  unchanged.

## Testing Strategy

Example-based unit tests (Vitest + jsdom), consistent with the existing suite:

- **Font/HTML config**: parse `theme.css` and `customer.html` and assert the font
  tokens, weights, and absence of Playfair/serif (Requirement 1).
- **Theme tokens**: assert the accent is the teal hex, radii tokens are `0`, and the
  base/text tokens are the light values (Requirements 3, 6).
- **AgentControls**: assert no suggestion chips render by default, the assistant
  input still exists, and intent-slot show/hide works (Requirement 2).
- **IntentSuggestionsBar**: assert the "Make it…" label and the "Balanced" display
  for the `blend` chip while the emitted keyword remains `blend` (Requirement 2).
- **MapView**: assert the empty state does not opaquely cover the map (e.g. its
  background is transparent / it is not full-bleed) and that the route color is the
  teal accent (Requirements 3, 4).
- **Existing tests** that assert the old prompts/structure are updated to match the
  new behavior (they encode requirements we are intentionally changing).

## Correctness Properties

### Property 1: Sans-serif consistency across font tokens

*For any* CSS custom property in `theme.css` named `--font-display` or
`--font-body`, the value SHALL contain only sans-serif font names and the generic
`sans-serif` keyword — no serif font or generic `serif` keyword appears.

**Validates: Requirements 1.3**

### Property 2: Square radius tokens

*For any* radius token (`--radius-sm`, `--radius-md`, `--radius-lg`), the value
SHALL be `0`.

**Validates: Requirements 6.1**

### Property 3: Chip exclusivity by route state

*For any* route state, the set of visible suggestion chips SHALL be: the four
Reshape_Chips when a route exists, and the empty set when no route exists — never
any legacy Suggested_Prompt_Chips.

**Validates: Requirements 2.1, 2.2, 2.3**
