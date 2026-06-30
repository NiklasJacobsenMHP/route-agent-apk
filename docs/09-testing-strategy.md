# Testing Strategy — AAOS Route Navigator APK

## Overview

The testing strategy covers both the web frontend (JS components) and the Android wrapper. The existing frontend has a vitest-based test suite with jsdom; the AAOS APK layer adds Android instrumented tests and WebView-specific verification.

## Current Test Infrastructure

### Frontend (Vitest + jsdom)

```json
{
  "scripts": {
    "test": "vitest --run"
  },
  "devDependencies": {
    "jsdom": "^25.0.1",
    "vitest": "^3.2.1"
  }
}
```

Existing test files:
- `AgentControls.test.js` — voice/text mode switching, submission flow
- `AutocompleteDropdown.test.js` — debounce, keyboard nav, selection
- `CarSelector.test.js` — selection toggling, subscriber notifications
- `IntentSuggestionsBar.test.js` — chip interactions, loading state
- `MainControls.test.js` — form assembly, autocomplete integration
- `MapView.test.js` — polyline decoding, route rendering
- `RouteController.test.js` — request lifecycle, error handling
- `integration.test.js` — full flow from submit to map render

### Test Pattern

Components are tested via their factory function with injected mocks:

```javascript
// Example: RouteController.test.js pattern
import { createRouteController } from './RouteController.js';

const mockMapView = { setRoute: vi.fn(), clear: vi.fn() };
const mockAgentControls = { showQuestions: vi.fn(), showReasoning: vi.fn() };

const controller = createRouteController({
  mapView: mockMapView,
  agentControls: mockAgentControls,
  summaryContainer: document.createElement('div'),
  statusContainer: document.createElement('div'),
  invokeFn: vi.fn().mockResolvedValue(mockResponse),
});
```

## Testing Layers for AAOS APK

### Layer 1: Unit Tests (Vitest)

Test all JS components in isolation. No changes needed from the current suite — these tests run in CI without Android.

**What to test:**
- Component state machines (mode transitions)
- Contract sanitization logic
- Distance/duration formatting
- Polyline decode error handling
- SSE parsing edge cases

### Layer 2: Integration Tests (Vitest + jsdom)

Test component interactions through the wiring in `main.js`:

```javascript
// integration.test.js pattern
test('submit form → route appears on map', async () => {
  // Setup: mock invokeAgent, create full component tree
  // Act: fill form, trigger submit
  // Assert: mapView.setRoute called with correct contract
});
```

### Layer 3: WebView Tests (Android Instrumented)

Verify that the web app loads and functions correctly inside the Android WebView:

```kotlin
@RunWith(AndroidJUnit4::class)
class WebViewIntegrationTest {
    @get:Rule
    val activityRule = ActivityScenarioRule(WebViewActivity::class.java)

    @Test
    fun appLoads() {
        activityRule.scenario.onActivity { activity ->
            val webView = activity.findWebView()
            // Verify page loaded
            assertNotNull(webView.url)
            assertTrue(webView.url!!.contains("index.html"))
        }
    }

    @Test
    fun javaScriptEnabled() {
        activityRule.scenario.onActivity { activity ->
            val webView = activity.findWebView()
            assertTrue(webView.settings.javaScriptEnabled)
        }
    }
}
```

### Layer 4: UI Tests (Espresso/UiAutomator)

For AAOS-specific UX validation:
- Touch target sizes meet 76 dp minimum
- Day/night mode transitions don't crash
- WebView renders without blank white screen
- Back button / home button behavior

### Layer 5: Network Mocking

For testing without a live agent, inject a mock fetch at the WebView level:

```javascript
// test-harness.js (loaded before main.js in test builds)
window.__MOCK_AGENT__ = true;

if (window.__MOCK_AGENT__) {
  window.fetch = async (url, opts) => {
    const body = JSON.parse(opts.body);
    if (body.op === 'autosuggest') {
      return new Response(JSON.stringify({ items: mockSuggestions }));
    }
    return new Response(JSON.stringify(mockRouteResponse));
  };
}
```

## Key Test Scenarios

### Route Request Flow

1. Fill origin + destination → submit → loading state shown → route rendered
2. Invalid coordinates → error state, controls remain usable
3. Network timeout → error state, no crash
4. Empty intent → agent returns error, displayed gracefully

### Conversational Re-Route

1. Active route exists → type "make it scenic" → new route renders
2. Chip tap → loading spinner on chip → route updates → spinner clears
3. Concurrent chip taps blocked (only one in-flight)

### Place Autocomplete

1. Type 3+ chars → debounce → suggestions appear
2. Select suggestion → coordinates stored → used in routing
3. Network failure → dropdown closes silently, no error shown
4. AbortController cancels stale requests

### Polyline Decoding

1. Valid HERE Flexible Polyline → coordinates decoded → rendered on map
2. Invalid/corrupted polyline → decode fails → empty state, error logged
3. Empty string → caught before decode attempt

### AAOS-Specific

1. WebView loads from `file:///android_asset/web/index.html`
2. MapLibre GL initializes with WebGL context
3. Day/night theme switch applies CSS custom properties
4. Activity recreation preserves nothing (expected: clean slate)

## Running Tests

```bash
# Frontend unit + integration tests
cd frontend && npm test

# Android instrumented tests (requires emulator or device)
cd android && ./gradlew connectedAndroidTest

# Full CI pipeline
npm test && cd android && ./gradlew assembleDebug connectedCheck
```

## Cross-References

- Component interfaces being tested: [03-frontend-components.md](03-frontend-components.md)
- API contract for mock data: [02-api-contract.md](02-api-contract.md)
- AAOS WebView config: [07-aaos-integration.md](07-aaos-integration.md)
