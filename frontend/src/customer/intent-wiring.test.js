/**
 * Integration tests for the route-state → intent-suggestions wiring.
 *
 * Exercises the real RouteController, AgentControls, and IntentSuggestionsBar
 * together (with a fake mapView + injected invoke) to verify the full flow:
 *   route calculated → chips appear, default prompts hide
 *   intent chip clicked → conversational submit fires, loading toggles
 *   new structured route → chips hide, default prompts restored
 *
 * Validates: Requirements R2.1, R2.2, R2.3, R2.4, R3.1, R3.2
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createRouteController } from './RouteController.js';
import { createAgentControls } from './AgentControls.js';
import { createIntentSuggestionsBar } from './IntentSuggestionsBar.js';

const ROUTE = {
  route: {
    polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
    waypoints: [{ type: 'origin', lat: 52.52, lng: 13.405 }],
    summary: { distance_m: 1000, duration_s: 600 },
  },
};

describe('Intent suggestions wiring', () => {
  let root;
  let mapView;
  let invokeFn;
  let agentControls;
  let intentSuggestions;
  let routeController;

  beforeEach(() => {
    root = document.createElement('div');
    document.body.appendChild(root);

    mapView = { setRoute: vi.fn(), clear: vi.fn() };
    invokeFn = vi.fn();

    const summaryContainer = document.createElement('div');
    const statusContainer = document.createElement('div');
    root.append(summaryContainer, statusContainer);

    const intentContainer = document.createElement('div');
    agentControls = createAgentControls(root, {
      onSubmit: (text) => routeController.handleConversationalSubmit(text),
      intentSuggestionsContainer: intentContainer,
    });

    intentSuggestions = createIntentSuggestionsBar({
      container: intentContainer,
      onIntentSelect: (intent) => routeController.handleConversationalSubmit(`make it ${intent}`),
    });

    routeController = createRouteController({
      mapView,
      agentControls,
      summaryContainer,
      statusContainer,
      invokeFn,
      onRouteAvailable: () => {
        intentSuggestions.show();
        agentControls.showIntentSuggestions();
      },
      onRouteCleared: () => {
        intentSuggestions.hide();
        agentControls.hideIntentSuggestions();
      },
    });
  });

  afterEach(() => {
    root.remove();
  });

  const chips = () => [...root.querySelectorAll('.intent-suggestions__chip')];

  it('hides intent chips before any route', () => {
    expect(intentSuggestions.isVisible()).toBe(false);
  });

  it('shows intent chips once a route is calculated', async () => {
    invokeFn.mockResolvedValueOnce(ROUTE);
    await routeController.handleStructuredSubmit({ destination: '48.1,11.5' });

    expect(intentSuggestions.isVisible()).toBe(true);
  });

  it('clicking an intent chip issues a conversational "make it <intent>" request', async () => {
    invokeFn.mockResolvedValueOnce(ROUTE); // initial route
    await routeController.handleStructuredSubmit({ destination: '48.1,11.5' });

    invokeFn.mockResolvedValueOnce(ROUTE); // reshaped route
    chips().find((c) => c.dataset.intent === 'scenic').click();

    // The conversational turn was issued with the intent keyword.
    expect(invokeFn).toHaveBeenLastCalledWith(
      expect.objectContaining({ prompt: 'make it scenic' })
    );

    // Chips were disabled while the reshaping request was pending.
    expect(chips().some((c) => c.disabled)).toBe(true);
  });

  it('re-enables chips after a reshaping request resolves and keeps them visible', async () => {
    invokeFn.mockResolvedValueOnce(ROUTE);
    await routeController.handleStructuredSubmit({ destination: '48.1,11.5' });

    invokeFn.mockResolvedValueOnce(ROUTE);
    chips().find((c) => c.dataset.intent === 'fun').click();
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();

    expect(chips().every((c) => !c.disabled)).toBe(true);
    expect(intentSuggestions.isVisible()).toBe(true);
  });

  it('hides intent chips when a new structured route is submitted, restoring them when it returns', async () => {
    invokeFn.mockResolvedValueOnce(ROUTE);
    await routeController.handleStructuredSubmit({ destination: '48.1,11.5' });
    expect(intentSuggestions.isVisible()).toBe(true);

    // New structured submit supersedes the route — chips hide until it returns.
    let resolveSecond;
    invokeFn.mockReturnValueOnce(new Promise((r) => { resolveSecond = r; }));
    const pending = routeController.handleStructuredSubmit({ destination: '49.0,9.0' });

    expect(intentSuggestions.isVisible()).toBe(false);

    resolveSecond(ROUTE);
    await pending;
    expect(intentSuggestions.isVisible()).toBe(true);
  });
});
