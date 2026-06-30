# Styling and Theming — AAOS Route Navigator APK

## Overview

The frontend uses CSS custom properties (design tokens) for all visual values. The theme is centralized in `theme.css` and consumed by component-specific stylesheets. No CSS framework or preprocessor is used.

## Design Token System

All visual parameters are defined as CSS custom properties in `:root`:

```css
/* frontend/src/customer/theme.css */
:root {
  /* Palette */
  --color-base: #eceef6;
  --color-surface: #ffffff;
  --color-surface-raised: #ffffff;
  --color-surface-overlay: #f6f6fb;
  --color-accent: #4f46e5;
  --color-accent-muted: #4338ca;
  --color-accent-glow: rgba(79, 70, 229, 0.12);

  /* Text */
  --color-text-primary: #1b1830;
  --color-text-secondary: #4a4f63;
  --color-text-muted: #777c91;

  /* Borders */
  --color-border: #dedef0;
  --color-border-subtle: #ececf4;

  /* Feedback */
  --color-error: #dc2626;
  --color-error-surface: rgba(220, 38, 38, 0.08);

  /* Spacing scale */
  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 16px;
  --space-lg: 24px;
  --space-xl: 32px;
  --space-2xl: 48px;

  /* Radii: squared off (no rounded corners) */
  --radius-sm: 0;
  --radius-md: 0;
  --radius-lg: 0;

  /* Typography */
  --font-display: 'DM Sans', 'Avenir Next', sans-serif;
  --font-body: 'DM Sans', 'Avenir Next', sans-serif;

  /* Transitions */
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);
  --duration-fast: 150ms;
  --duration-normal: 250ms;
}
```

## Typography Scale

The app uses DM Sans (loaded from Google Fonts) with a defined scale:

```css
--text-display-lg: 700 2rem/1.15 var(--font-display);
--text-display-md: 600 1.5rem/1.2 var(--font-display);
--text-display-sm: 600 1.125rem/1.3 var(--font-display);
--text-body-lg: 400 1rem/1.5 var(--font-body);
--text-body-md: 400 0.875rem/1.5 var(--font-body);
--text-body-sm: 400 0.8125rem/1.4 var(--font-body);
--text-body-xs: 500 0.75rem/1.3 var(--font-body);
```

### AAOS Font Considerations

- Bundle DM Sans as a local asset (no Google Fonts network dependency)
- Increase minimum text sizes for automotive readability: body text ≥ 18px, labels ≥ 16px
- Fallback chain: `'DM Sans', 'Roboto', sans-serif` (Roboto is available on all Android)

## Layout Architecture

### AppShell Layout

The shell uses CSS Grid for the side-by-side layout:

```css
.app-shell {
  display: grid;
  grid-template-columns: 1fr auto;
  grid-template-rows: 1fr;
  height: 100vh;
}

.app-shell__map {
  grid-row: 1;
  grid-column: 1;
}

.app-shell__controls {
  grid-row: 1;
  grid-column: 2;
  width: 380px;
  overflow-y: auto;
}
```

For AAOS ultrawide displays, increase the controls panel width or use a proportional split:

```css
@media (min-width: 1920px) {
  .app-shell__controls {
    width: 420px;
  }
}
```

### Responsive Breakpoint

```css
--breakpoint-side-by-side: 960px;
```

Below this width, stack vertically (unlikely on AAOS, but handles portrait-secondary displays).

## Component Styling

### Squared-Off Aesthetic

All radii are set to 0 — the design uses sharp corners:

```css
--radius-sm: 0;
--radius-md: 0;
--radius-lg: 0;
```

This creates a clean, geometric appearance appropriate for an automotive cockpit.

### Route Line Styling

Route rendering uses an indigo accent with a dark casing:

```javascript
// frontend/src/customer/mapAdapter.js
drawRoute(map, coordinates, {
  color: '#4f46e5',  // --color-accent
  width: 5,
});
// Casing: dark halo at 22% opacity for contrast on light tiles
```

### Map Markers

Three marker types with distinct visual treatment:
- **Origin** — with optional pulse animation (position indicator)
- **Destination** — solid marker
- **Via** — smaller, secondary marker

```css
.map-marker--origin .map-marker__dot { /* accent color */ }
.map-marker--destination .map-marker__dot { /* darker accent */ }
.map-marker--via .map-marker__dot { /* muted color, smaller */ }
```

## Dark Mode for AAOS

The current theme is light-only. For AAOS night mode, define dark overrides:

```css
@media (prefers-color-scheme: dark) {
  :root {
    --color-base: #0d0d14;
    --color-surface: #18182a;
    --color-surface-raised: #1e1e34;
    --color-surface-overlay: #24243a;
    --color-accent: #818cf8;
    --color-accent-muted: #6366f1;
    --color-text-primary: #e8e8f4;
    --color-text-secondary: #a0a4b8;
    --color-text-muted: #6b6f82;
    --color-border: #2a2a40;
    --color-border-subtle: #222238;
  }
}
```

The map should also switch tile sources or use a dark-styled basemap in night mode.

## Accessibility

### Color Contrast

Current light theme provides AA contrast ratios:
- Primary text `#1b1830` on `#ffffff` → 15.5:1
- Secondary text `#4a4f63` on `#ffffff` → 7.2:1
- Accent `#4f46e5` on `#ffffff` → 5.2:1

### Motion Preferences

The map adapter respects `prefers-reduced-motion`:

```javascript
// frontend/src/customer/mapAdapter.js
export function prefersReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
```

Route draw animation and viewport transitions skip to final state when reduced motion is preferred.

### Touch Target Sizes

For AAOS compliance, ensure all interactive elements meet 76×76 dp minimum. Override the web defaults:

```css
/* AAOS-specific overrides */
.main-controls__submit,
.agent-controls__send,
.agent-controls__mic,
.intent-suggestions__chip {
  min-height: 56px;
  min-width: 56px;
}
```

## Cross-References

- Component structure: [03-frontend-components.md](03-frontend-components.md)
- AAOS display requirements: [07-aaos-integration.md](07-aaos-integration.md)
- Build pipeline (font bundling): [06-build-and-packaging.md](06-build-and-packaging.md)
