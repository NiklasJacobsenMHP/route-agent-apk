# Requirements: swap-frontend-routes

## Overview

Swap the URL structure so the customer view becomes the root (`/`) and the debug view moves to `/debug-view`.

## Requirements

### 1. Customer view at root

- **1.1** `index.html` SHALL load the customer view (`/src/customer/main.js`) so that navigating to `/` serves the customer-facing UI.
- **1.2** The `<title>` of `index.html` SHALL reflect the customer view (e.g. "Route Navigator").
- **1.3** `index.html` SHALL include all `<head>` resources currently in `customer.html` (Google Fonts link, etc.).

### 2. Debug view at /debug-view

- **2.1** A file named `debug-view.html` SHALL load the debug view (`/src/debug/main.js`) so that navigating to `/debug-view` (or `/debug-view.html`) serves the debug UI.
- **2.2** The `<title>` of `debug-view.html` SHALL remain "Route Agent — Debug View".
- **2.3** `debug-view.html` SHALL include all `<head>` resources currently in `index.html` (Leaflet CSS, etc.).

### 3. Vite build config updated

- **3.1** The `rollupOptions.input` in `vite.config.js` SHALL map `main` → `index.html` and `debug` → `debug-view.html`.
- **3.2** The old `customer.html` entry SHALL be removed from `rollupOptions.input`.

### 4. No dangling references

- **4.1** The file `customer.html` SHALL be deleted after its content is merged into `index.html`.
- **4.2** Any source file that references `customer.html` by path SHALL be updated to reference `index.html` instead.

### 5. Tests remain green

- **5.1** `theme-refresh.test.js` reads `../../customer.html` by relative path. After the rename, its path reference SHALL be updated to `../../index.html` so the test continues to pass.
