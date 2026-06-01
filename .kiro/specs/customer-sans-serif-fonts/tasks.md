# Implementation Plan: Customer UI Refresh (fonts, theme, layout, chips)

## Overview

A visual + usability refresh of the customer page: sans-serif typography, a readable
light/teal theme, an always-visible map, removal of the legacy suggestion chips
(keeping only the friendlier reshape chips), a consolidated control panel, and
square corners. Driven mostly by `theme.css` token changes, with targeted edits to
`customer.html`, the map, AgentControls, IntentSuggestionsBar, the layout, and
`main.js`. No functionality is removed.

## Tasks

- [x] 1. Theme tokens and fonts
  - [x] 1.1 Rework `theme.css` color tokens to the light + teal palette (surfaces,
        accent `#0d9488`, near-black text, borders, error), set all
        `--radius-*` tokens to `0`, and point `--font-display` at DM Sans.
    - _Requirements: 1.1, 1.2, 1.3, 1.5, 3.1, 3.2, 3.3, 3.5, 6.1_
  - [x] 1.2 Update the Google Fonts link in `customer.html` to load only DM Sans
        (weights 300–700); remove Playfair Display.
    - _Requirements: 1.4_

- [x] 2. Always-visible map + teal route
  - [x] 2.1 In `map-view.css`, make the empty state non-opaque (small hint pill, not
        full-bleed) so the map is always visible; switch amber marker shadows to
        teal/accent.
    - _Requirements: 4.1, 4.2, 4.3, 3.4_
  - [x] 2.2 In `MapView.js` and `mapAdapter.js`, render the route line in the teal
        accent with a light casing.
    - _Requirements: 3.4_

- [x] 3. Remove legacy suggestion chips; friendlier reshape label
  - [x] 3.1 Remove `DEFAULT_PROMPTS` and the prompts row from `AgentControls.js`;
        keep the text/voice input and reply surface. Simplify
        `showIntentSuggestions()`/`hideIntentSuggestions()` to toggle the intent
        slot. Add a secondary "Ask the assistant" label.
    - _Requirements: 2.1, 2.3, 2.5, 5.3_
  - [x] 3.2 In `IntentSuggestionsBar.js`, change the group label to "Make it…" and
        the `blend` chip display to "Balanced" (keyword stays `blend`).
    - _Requirements: 2.2, 2.4_
  - [x] 3.3 In `agent-controls.css` / `intent-suggestions.css`, drop the unused
        prompt-chip styles, square the chips, and style the assistant label/divider.
    - _Requirements: 2.4, 5.3, 6.2_

- [x] 4. Consolidated layout
  - [x] 4.1 Re-lay-out `app-shell.css`: map dominant + always visible, controls as a
        single right panel (wide) / below the map (narrow); collapse the empty
        `options` region; light theme surfaces; square corners.
    - _Requirements: 4.1, 5.1, 5.4, 6.2_
  - [x] 4.2 Reorder `main.js` mounts into one flow (header → route form → vehicle →
        summary/status → assistant); mount CarSelector into the controls region.
        Tidy `car-selector.css` into a compact inline toggle.
    - _Requirements: 5.1, 5.2, 5.5_

- [x] 5. Update affected tests
  - [x] 5.1 Update `AgentControls.test.js` and `integration.test.js` to reflect the
        removal of suggestion chips (no default prompt buttons; assistant input
        intact); update the intent-slot toggle tests.
    - _Requirements: 2.1, 2.3, 2.5_
  - [x]* 5.2 Add unit tests: teal accent + zero radii tokens in `theme.css`; DM
        Sans-only fonts link; IntentSuggestionsBar "Make it…" label and "Balanced"
        display with `blend` keyword; MapView empty state not opaque + teal route.
    - _Requirements: 1.3, 1.4, 2.2, 2.4, 3.1, 3.4, 4.2, 6.1_

- [x] 6. Final checkpoint
  - Run the full frontend test suite and production build; verify visually.

## Notes

- Tasks marked `*` are optional (extra test coverage) and can be skipped for a
  faster MVP; the existing-test updates in 5.1 are NOT optional because the current
  tests assert behavior we are intentionally changing.
- The token architecture means most color/radius/font changes propagate
  automatically; only a few hardcoded values (route line, marker shadows, dropdown
  shadow) are edited by hand.
- AppShell keeps its three regions and DOM order (pinned by integration tests); the
  layout change is via CSS grid placement + where `main.js` mounts CarSelector.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "3.2"] },
    { "id": 1, "tasks": ["2.1", "2.2", "3.1", "3.3"] },
    { "id": 2, "tasks": ["4.1", "4.2"] },
    { "id": 3, "tasks": ["5.1", "5.2"] },
    { "id": 4, "tasks": ["6"] }
  ]
}
```
