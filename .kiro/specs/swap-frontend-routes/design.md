# Design: swap-frontend-routes

## Approach

Pure file-rename + content-merge with no architectural change. The two HTML entry points swap roles; the Vite config and one test file are updated to match.

## File changes

| Before | After | What changes |
|---|---|---|
| `index.html` | `index.html` | Content replaced with current `customer.html` content |
| `customer.html` | _(deleted)_ | Merged into new `index.html` |
| _(new)_ | `debug-view.html` | Content from old `index.html` |
| `vite.config.js` | `vite.config.js` | Input map updated |
| `theme-refresh.test.js` | `theme-refresh.test.js` | Path reference updated |

## index.html (after)

Copy the full content of the current `customer.html` verbatim. No other changes.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Route Navigator</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700&display=swap" rel="stylesheet" />
</head>
<body>
  <div id="app"></div>
  <script type="module" src="/src/customer/main.js"></script>
</body>
</html>
```

## debug-view.html (new)

Copy the full content of the current `index.html` verbatim. No other changes.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Route Agent — Debug View</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
</head>
<body>
  <div id="app"></div>
  <script type="module" src="/src/debug/main.js"></script>
</body>
</html>
```

## vite.config.js (after)

```js
input: {
  main:  resolve(__dirname, 'index.html'),
  debug: resolve(__dirname, 'debug-view.html'),
},
```

## theme-refresh.test.js (after)

One line changes:

```js
// Before
const customerHtml = readFileSync(resolve(here, '../../customer.html'), 'utf8');

// After
const customerHtml = readFileSync(resolve(here, '../../index.html'), 'utf8');
```

The variable name `customerHtml` can stay as-is — it's internal and changing it would be noise.

## Dev-server routing

Vite's dev server serves HTML files by their filename. After this change:
- `/` → `index.html` (customer view) ✓
- `/debug-view.html` → `debug-view.html` (debug view) ✓

No extra Vite server configuration is needed.
