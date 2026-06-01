/**
 * RouteController — Unit Tests
 * Validates: Requirements R3.3, R4.4, R6.3, R6.4
 * Design: Components and Interfaces / RouteController, Correctness Properties / Property 5
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import {
  createRouteController,
  formatDistance,
  formatDuration,
  sanitizeContract,
} from './RouteController.js';

describe('RouteController', () => {
  let mapView;
  let agentControls;
  let summaryContainer;
  let statusContainer;
  let invokeFn;

  beforeEach(() => {
    mapView = { setRoute: vi.fn(), clear: vi.fn() };
    agentControls = { showQuestions: vi.fn(), showReasoning: vi.fn(), clearReasoning: vi.fn() };
    summaryContainer = document.createElement('div');
    statusContainer = document.createElement('div');
    document.body.appendChild(summaryContainer);
    document.body.appendChild(statusContainer);
    invokeFn = vi.fn();
  });

  afterEach(() => {
    summaryContainer.remove();
    statusContainer.remove();
  });

  function createController(overrides = {}) {
    return createRouteController({
      mapView,
      agentControls,
      summaryContainer,
      statusContainer,
      invokeFn,
      ...overrides,
    });
  }

  function mockSuccessResponse(data) {
    invokeFn.mockResolvedValueOnce(data);
  }

  function mockErrorResponse(status = 500) {
    invokeFn.mockRejectedValueOnce(new Error(`Request failed (${status})`));
  }

  function mockNetworkError() {
    invokeFn.mockRejectedValueOnce(new Error('Network error'));
  }

  const MOCK_ROUTE_RESPONSE = {
    route: {
      polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
      waypoints: [
        { type: 'origin', lat: 52.52, lng: 13.405, name: 'Berlin' },
        { type: 'destination', lat: 48.137, lng: 11.576, name: 'Munich' },
      ],
      summary: { distance_m: 584000, duration_s: 21600 },
    },
  };

  const MOCK_ROUTE_WITH_SCORES = {
    route: {
      polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
      waypoints: [
        { type: 'origin', lat: 52.52, lng: 13.405 },
        { type: 'destination', lat: 48.137, lng: 11.576 },
      ],
      summary: { distance_m: 100000, duration_s: 3600 },
    },
    shaping: {
      scores: { scenic: 0.8, speed: 0.6 },
      weights: { scenic: 1.2, speed: 0.8 },
    },
  };

  describe('Structured submit (R3.3)', () => {
    it('issues a POST to /api/invoke with agent-compatible payload', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        origin: 'Berlin',
        destination: 'Munich',
        stopovers: ['Leipzig'],
        vehicle: { type: 'sporty' },
      });

      expect(invokeFn).toHaveBeenCalledWith({
        prompt: 'balanced route',
        origin: 'Berlin',
        destination: 'Munich',
        stopovers: ['Leipzig'],
        vehicle: { type: 'sporty' },
      });
    });

    it('feeds the contract to MapView on success', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      expect(mapView.setRoute).toHaveBeenCalledWith(
        expect.objectContaining({
          polyline: MOCK_ROUTE_RESPONSE.route.polyline,
          waypoints: MOCK_ROUTE_RESPONSE.route.waypoints,
        })
      );
    });

    it('stores the contract accessible via getContract()', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      expect(ctrl.getContract()).toBeNull();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      expect(ctrl.getContract()).not.toBeNull();
      expect(ctrl.getContract().polyline).toBe(MOCK_ROUTE_RESPONSE.route.polyline);
    });
  });

  describe('Conversational submit (R4.4)', () => {
    it('issues a POST to /api/invoke with prompt from conversational text', async () => {
      mockSuccessResponse({ questions: ['Where would you like to go?'] });
      const ctrl = createController();

      await ctrl.handleConversationalSubmit('Take me somewhere scenic');

      expect(invokeFn).toHaveBeenCalledWith({
        prompt: 'Take me somewhere scenic',
        origin: '',
        destination: '',
        stopovers: [],
        vehicle: undefined,
      });
    });

    it('passes clarifying questions to AgentControls', async () => {
      const questions = ['Do you prefer coastal or mountain routes?'];
      mockSuccessResponse({ questions });
      const ctrl = createController();

      await ctrl.handleConversationalSubmit('Fun drive');

      expect(agentControls.showQuestions).toHaveBeenCalledWith(questions);
    });

    it('feeds the contract to MapView when conversation returns a route', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      await ctrl.handleConversationalSubmit('Take me to Munich');

      expect(mapView.setRoute).toHaveBeenCalled();
    });
  });

  describe('Agent reasoning (shaping.rationale)', () => {
    it('surfaces the rationale to AgentControls on a successful route', async () => {
      mockSuccessResponse({
        ...MOCK_ROUTE_RESPONSE,
        shaping: { rationale: 'Chose the river road for scenery.' },
      });
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({ destination: 'Munich' });

      expect(agentControls.showReasoning).toHaveBeenCalledWith('Chose the river road for scenery.');
    });

    it('does not expose internal scoring fields, only the rationale', async () => {
      mockSuccessResponse({
        ...MOCK_ROUTE_RESPONSE,
        shaping: { rationale: 'Balanced route.', scores: { total: 0.9 }, weights: { nature: 0.5 } },
      });
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({ destination: 'Munich' });

      // Only the prose rationale is passed onward; scores/weights are never surfaced.
      expect(agentControls.showReasoning).toHaveBeenCalledWith('Balanced route.');
      const contract = ctrl.getContract();
      expect(contract).not.toHaveProperty('scores');
      expect(contract).not.toHaveProperty('shaping');
    });

    it('clears the reasoning on error', async () => {
      mockErrorResponse(500);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({ destination: 'Munich' });

      expect(agentControls.clearReasoning).toHaveBeenCalled();
    });
  });

  describe('Error/empty states (R6.3)', () => {
    it('shows error state on network failure', async () => {
      mockNetworkError();
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      const status = statusContainer.querySelector('.route-status--error');
      expect(status).not.toBeNull();
      expect(status.textContent).toContain('try again');
    });

    it('shows error state on HTTP error', async () => {
      mockErrorResponse(500);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      const status = statusContainer.querySelector('.route-status--error');
      expect(status).not.toBeNull();
    });

    it('shows error state when response contains error field', async () => {
      mockSuccessResponse({ error: 'No route found' });
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Nowhere',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      const status = statusContainer.querySelector('.route-status--error');
      expect(status).not.toBeNull();
    });

    it('shows empty state when no route and no questions returned', async () => {
      mockSuccessResponse({});
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Void',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      const status = statusContainer.querySelector('.route-status--empty');
      expect(status).not.toBeNull();
    });

    it('controls remain usable after error (no thrown exception)', async () => {
      mockNetworkError();
      const ctrl = createController();

      // First request fails
      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      // Second request should still work
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      expect(mapView.setRoute).toHaveBeenCalled();
    });

    it('shows loading state during request', async () => {
      let resolveRequest;
      invokeFn.mockReturnValueOnce(
        new Promise((resolve) => {
          resolveRequest = resolve;
        })
      );

      const ctrl = createController();
      const promise = ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      // Check loading state is shown
      const loading = statusContainer.querySelector('.route-status--loading');
      expect(loading).not.toBeNull();
      expect(loading.textContent).toContain('Finding');

      // Resolve the request with the parsed contract (invokeFn returns data directly)
      resolveRequest(MOCK_ROUTE_RESPONSE);
      await promise;
    });

    it('hides status on successful route', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      expect(statusContainer.hidden).toBe(true);
    });
  });

  describe('Route summary display (R6.4)', () => {
    it('renders distance and duration in driver-facing units', async () => {
      mockSuccessResponse(MOCK_ROUTE_RESPONSE);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });

      const summary = summaryContainer.querySelector('.route-summary');
      expect(summary).not.toBeNull();

      const distance = summary.querySelector('.route-summary__distance');
      expect(distance.textContent).toBe('584 km');

      const duration = summary.querySelector('.route-summary__duration');
      expect(duration.textContent).toBe('6 h');
    });

    it('does NOT expose internal scoring fields', async () => {
      mockSuccessResponse(MOCK_ROUTE_WITH_SCORES);
      const ctrl = createController();

      await ctrl.handleStructuredSubmit({
        destination: 'Munich',
        stopovers: [],
        vehicle: { type: 'sporty' },
      });

      // The summary container should not contain any scoring text
      const text = summaryContainer.textContent;
      expect(text).not.toContain('scenic');
      expect(text).not.toContain('score');
      expect(text).not.toContain('weight');
      expect(text).not.toContain('0.8');
      expect(text).not.toContain('0.6');
      expect(text).not.toContain('1.2');

      // The contract stored should not have shaping data
      const contract = ctrl.getContract();
      expect(contract).not.toHaveProperty('shaping');
      expect(contract).not.toHaveProperty('scores');
    });
  });

  describe('destroy', () => {
    it('clears contract and containers', () => {
      const ctrl = createController();
      ctrl.destroy();

      expect(ctrl.getContract()).toBeNull();
      expect(summaryContainer.innerHTML).toBe('');
      expect(statusContainer.innerHTML).toBe('');
    });
  });
});

describe('formatDistance', () => {
  it('formats meters for short distances', () => {
    expect(formatDistance(500)).toBe('500 m');
    expect(formatDistance(0)).toBe('0 m');
    expect(formatDistance(999)).toBe('999 m');
  });

  it('formats kilometers for longer distances', () => {
    expect(formatDistance(1000)).toBe('1.0 km');
    expect(formatDistance(1500)).toBe('1.5 km');
    expect(formatDistance(42195)).toBe('42.2 km');
  });

  it('rounds km for very long distances', () => {
    expect(formatDistance(584000)).toBe('584 km');
    expect(formatDistance(150000)).toBe('150 km');
  });

  it('returns empty string for invalid input', () => {
    expect(formatDistance(NaN)).toBe('');
    expect(formatDistance(undefined)).toBe('');
  });
});

describe('formatDuration', () => {
  it('formats short durations as < 1 min', () => {
    expect(formatDuration(30)).toBe('< 1 min');
    expect(formatDuration(0)).toBe('< 1 min');
  });

  it('formats minutes', () => {
    expect(formatDuration(60)).toBe('1 min');
    expect(formatDuration(300)).toBe('5 min');
    expect(formatDuration(2700)).toBe('45 min');
  });

  it('formats hours and minutes', () => {
    expect(formatDuration(3600)).toBe('1 h');
    expect(formatDuration(5400)).toBe('1 h 30 min');
    expect(formatDuration(21600)).toBe('6 h');
  });

  it('returns empty string for invalid input', () => {
    expect(formatDuration(NaN)).toBe('');
    expect(formatDuration(undefined)).toBe('');
  });
});

describe('sanitizeContract', () => {
  it('returns null for missing response', () => {
    expect(sanitizeContract(null)).toBeNull();
    expect(sanitizeContract(undefined)).toBeNull();
    expect(sanitizeContract({})).toBeNull();
  });

  it('extracts only driver-facing fields from route', () => {
    const response = {
      route: {
        polyline: 'abc123',
        waypoints: [{ type: 'origin', lat: 1, lng: 2 }],
        summary: { distance_m: 1000, duration_s: 60 },
      },
      shaping: { scores: { scenic: 0.9 }, weights: { scenic: 1.0 } },
    };

    const result = sanitizeContract(response);
    expect(result).toEqual({
      polyline: 'abc123',
      waypoints: [{ type: 'origin', lat: 1, lng: 2 }],
      summary: { distance_m: 1000, duration_s: 60 },
    });
    expect(result).not.toHaveProperty('shaping');
  });

  it('handles missing summary gracefully', () => {
    const response = {
      route: {
        polyline: 'abc123',
        waypoints: [],
      },
    };

    const result = sanitizeContract(response);
    expect(result.polyline).toBe('abc123');
    expect(result.summary).toBeUndefined();
  });
});

describe('Route state callbacks (R3.1, R3.2, R3.3)', () => {
  let mapView;
  let summaryContainer;
  let statusContainer;
  let invokeFn;

  const ROUTE = {
    route: {
      polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
      waypoints: [{ type: 'origin', lat: 52.52, lng: 13.405 }],
      summary: { distance_m: 1000, duration_s: 600 },
    },
  };

  beforeEach(() => {
    mapView = { setRoute: vi.fn(), clear: vi.fn() };
    summaryContainer = document.createElement('div');
    statusContainer = document.createElement('div');
    invokeFn = vi.fn();
  });

  function make(overrides = {}) {
    return createRouteController({ mapView, summaryContainer, statusContainer, invokeFn, ...overrides });
  }

  it('invokes onRouteAvailable with the contract after a successful route', async () => {
    const onRouteAvailable = vi.fn();
    invokeFn.mockResolvedValueOnce(ROUTE);
    const rc = make({ onRouteAvailable });

    await rc.handleStructuredSubmit({ destination: '48.1,11.5' });

    expect(onRouteAvailable).toHaveBeenCalledTimes(1);
    expect(onRouteAvailable.mock.calls[0][0].polyline).toBe(ROUTE.route.polyline);
    // Fires together with the map update.
    expect(mapView.setRoute).toHaveBeenCalledTimes(1);
  });

  it('does not invoke onRouteAvailable when no route comes back', async () => {
    const onRouteAvailable = vi.fn();
    invokeFn.mockResolvedValueOnce({ questions: [] });
    const rc = make({ onRouteAvailable });

    await rc.handleStructuredSubmit({ destination: '48.1,11.5' });
    expect(onRouteAvailable).not.toHaveBeenCalled();
  });

  it('invokes onRouteCleared on a new structured submit when a route already exists', async () => {
    const onRouteCleared = vi.fn();
    invokeFn.mockResolvedValueOnce(ROUTE).mockResolvedValueOnce(ROUTE);
    const rc = make({ onRouteCleared });

    await rc.handleStructuredSubmit({ destination: '48.1,11.5' }); // first route, nothing to clear
    expect(onRouteCleared).not.toHaveBeenCalled();

    await rc.handleStructuredSubmit({ destination: '49.0,9.0' }); // supersedes existing route
    expect(onRouteCleared).toHaveBeenCalledTimes(1);
  });

  it('keeps the route on a conversational (intent) submit — no clear callback', async () => {
    const onRouteAvailable = vi.fn();
    const onRouteCleared = vi.fn();
    invokeFn.mockResolvedValueOnce(ROUTE).mockResolvedValueOnce(ROUTE);
    const rc = make({ onRouteAvailable, onRouteCleared });

    await rc.handleStructuredSubmit({ destination: '48.1,11.5' });
    await rc.handleConversationalSubmit('make it scenic');

    expect(onRouteCleared).not.toHaveBeenCalled();
    expect(onRouteAvailable).toHaveBeenCalledTimes(2); // initial + reshaped
  });
});
