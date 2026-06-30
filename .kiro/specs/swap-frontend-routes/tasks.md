# Implementation Plan: swap-frontend-routes

## Overview

Swap the URL structure so the customer view becomes the root (`/`) and the debug view moves to `/debug-view`. This involves renaming/replacing HTML entry points, updating the Vite config, and fixing a test path reference.

## Task Dependency Graph

```
1 → 2 → 3 → 4 → 5 → 6
```

Tasks 1–5 are sequential file changes; Task 6 runs tests after all changes are in place.

## Tasks

- [x] 1. Replace `index.html` with customer view content
  - Overwrite `frontend/index.html` with the full content of the current `frontend/customer.html`
  - Verify: `index.html` contains `src="/src/customer/main.js"` and the DM Sans font link

- [x] 2. Create `debug-view.html`
  - Create `frontend/debug-view.html` with the full content of the current `frontend/index.html` (before step 1 overwrites it)
  - Verify: `debug-view.html` contains `src="/src/debug/main.js"` and the Leaflet CSS link

- [x] 3. Delete `customer.html`
  - Delete `frontend/customer.html`
  - Verify: file no longer exists

- [x] 4. Update `vite.config.js`
  - Change the `rollupOptions.input` entry from `customer: resolve(__dirname, 'customer.html')` to `debug: resolve(__dirname, 'debug-view.html')`
  - Verify: config has `main → index.html` and `debug → debug-view.html`; no `customer` key remains

- [x] 5. Update `theme-refresh.test.js`
  - Change `resolve(here, '../../customer.html')` to `resolve(here, '../../index.html')`
  - Verify: test file references `index.html`, not `customer.html`

- [x] 6. Run tests
  - Run `npm run test` (or `vitest --run`) in `frontend/`
  - Verify: all tests pass, no path-not-found errors

## Notes

- Tasks 1 and 2 must be done together conceptually: `debug-view.html` needs the original `index.html` content, and `index.html` needs the `customer.html` content. Read both source files before writing either.
- The variable name `customerHtml` in `theme-refresh.test.js` can stay as-is after the path fix.
