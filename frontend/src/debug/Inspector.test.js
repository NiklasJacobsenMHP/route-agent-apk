/**
 * Inspector — Unit Tests
 * Validates: Requirements R4.1, R4.2, R4.3, R4.4
 * Design: Components and Interfaces / Inspector, Correctness Properties / Property 4
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createInspector } from './Inspector.js';

/** Full mock contract matching the structure from DebugRouteController */
const MOCK_CONTRACT = {
  route: {
    polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
    waypoints: [
      { type: 'origin', lat: 52.52, lng: 13.405, name: 'Berlin' },
      { type: 'via', lat: 50.11, lng: 8.68, name: 'Frankfurt' },
      { type: 'destination', lat: 48.137, lng: 11.576, name: 'Munich' },
    ],
    summary: { distance_m: 584000, duration_s: 21600 },
  },
  shaping: {
    scores: { scenic: 0.8, speed: 0.6, safety: 0.9 },
    weights: { scenic: 1.2, speed: 0.8, safety: 1.0 },
    intent: 'fun_drive',
    assumed_default: false,
    iterations: 3,
    degraded: false,
  },
  advisories: [
    { type: 'weather', message: 'Rain expected on segment 2' },
    { type: 'thermal', message: 'Cold tires detected' },
  ],
  weather_checked: true,
  thermal_checked: true,
  warmup_waypoint: null,
};

const MOCK_ERROR = {
  error: 'No route found',
  code: 'ROUTE_NOT_FOUND',
  details: { reason: 'destination unreachable', attempted_iterations: 5 },
};

describe('Inspector', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  describe('Structure and developer separation (R4.4)', () => {
    it('creates the inspector with developer-only data attribute', () => {
      const inspector = createInspector({ container });

      const root = container.querySelector('.inspector');
      expect(root).not.toBeNull();
      expect(root.getAttribute('data-developer-panel')).toBe('true');
    });

    it('displays a DEVELOPER ONLY badge', () => {
      createInspector({ container });

      const badge = container.querySelector('.inspector__dev-badge');
      expect(badge).not.toBeNull();
      expect(badge.textContent).toBe('DEVELOPER ONLY');
    });

    it('has a collapse button for independent visibility (R4.2)', () => {
      createInspector({ container });

      const btn = container.querySelector('.inspector__collapse-btn');
      expect(btn).not.toBeNull();
      expect(btn.getAttribute('aria-expanded')).toBe('true');
    });

    it('collapse button toggles body visibility', () => {
      createInspector({ container });

      const btn = container.querySelector('.inspector__collapse-btn');
      const body = container.querySelector('.inspector__body');

      expect(body.hidden).toBe(false);

      btn.click();
      expect(body.hidden).toBe(true);
      expect(btn.getAttribute('aria-expanded')).toBe('false');

      btn.click();
      expect(body.hidden).toBe(false);
      expect(btn.getAttribute('aria-expanded')).toBe('true');
    });
  });

  describe('Full contract rendering (R4.1 — Property 4)', () => {
    it('renders per-axis scores', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('scenic: 0.8');
      expect(text).toContain('speed: 0.6');
      expect(text).toContain('safety: 0.9');
    });

    it('renders weights', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('scenic: 1.2');
      expect(text).toContain('speed: 0.8');
      expect(text).toContain('safety: 1');
    });

    it('renders intent', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('fun_drive');
    });

    it('renders assumed_default', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('Assumed Default');
      expect(text).toContain('false');
    });

    it('renders iterations', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('Iterations');
      expect(text).toContain('3');
    });

    it('renders degraded', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('Degraded');
      expect(text).toContain('false');
    });

    it('renders advisories', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('Rain expected on segment 2');
      expect(text).toContain('Cold tires detected');
    });

    it('renders weather_checked flag', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('weather_checked');
      expect(text).toContain('true');
    });

    it('renders thermal_checked flag', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('thermal_checked');
      expect(text).toContain('true');
    });

    it('renders warmup_waypoint (null case)', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      const text = container.textContent;
      expect(text).toContain('warmup_waypoint');
      expect(text).toContain('null');
    });

    it('renders warmup_waypoint when present', () => {
      const contractWithWarmup = {
        ...MOCK_CONTRACT,
        warmup_waypoint: { lat: 52.0, lng: 13.0, name: 'Warmup Point' },
      };
      const inspector = createInspector({ container });
      inspector.setContract(contractWithWarmup);

      const text = container.textContent;
      expect(text).toContain('warmup_waypoint');
      expect(text).toContain('Warmup Point');
    });

    it('renders empty advisories as "None"', () => {
      const contractNoAdvisories = { ...MOCK_CONTRACT, advisories: [] };
      const inspector = createInspector({ container });
      inspector.setContract(contractNoAdvisories);

      const text = container.textContent;
      expect(text).toContain('None');
    });

    it('shows empty state when contract is null', () => {
      const inspector = createInspector({ container });
      inspector.setContract(null);

      const text = container.textContent;
      expect(text).toContain('No contract available');
    });
  });

  describe('Route on map with via markers (R4.2)', () => {
    it('renders waypoints with distinct types when no map factory provided', () => {
      const inspector = createInspector({ container });
      inspector.setContract(MOCK_CONTRACT);

      // Without a map factory, falls back to waypoint list
      const waypoints = container.querySelectorAll('.inspector__waypoint');
      expect(waypoints.length).toBe(3);

      const origin = container.querySelector('.inspector__waypoint--origin');
      expect(origin).not.toBeNull();
      expect(origin.textContent).toContain('origin');
      expect(origin.textContent).toContain('Berlin');

      const via = container.querySelector('.inspector__waypoint--via');
      expect(via).not.toBeNull();
      expect(via.textContent).toContain('via');
      expect(via.textContent).toContain('Frankfurt');

      const dest = container.querySelector('.inspector__waypoint--destination');
      expect(dest).not.toBeNull();
      expect(dest.textContent).toContain('destination');
      expect(dest.textContent).toContain('Munich');
    });

    it('uses injectable createMapFn when provided', () => {
      const mockMapFn = vi.fn().mockReturnValue({ destroy: vi.fn() });
      const inspector = createInspector({ container, createMapFn: mockMapFn });
      inspector.setContract(MOCK_CONTRACT);

      expect(mockMapFn).toHaveBeenCalledTimes(1);
      const [mapContainer, route] = mockMapFn.mock.calls[0];
      expect(mapContainer).toBeInstanceOf(HTMLElement);
      expect(route).toEqual(MOCK_CONTRACT.route);
    });

    it('renders map error state when createMapFn throws (R4.3)', () => {
      const mockMapFn = vi.fn().mockImplementation(() => {
        throw new Error('Tile load failure');
      });
      const inspector = createInspector({ container, createMapFn: mockMapFn });
      inspector.setContract(MOCK_CONTRACT);

      const mapError = container.querySelector('.inspector__map-error');
      expect(mapError).not.toBeNull();
      expect(mapError.textContent).toContain('Tile load failure');
    });

    it('map failure does not suppress contract display (R4.3)', () => {
      const mockMapFn = vi.fn().mockImplementation(() => {
        throw new Error('Network error');
      });
      const inspector = createInspector({ container, createMapFn: mockMapFn });
      inspector.setContract(MOCK_CONTRACT);

      // Map shows error
      const mapError = container.querySelector('.inspector__map-error');
      expect(mapError).not.toBeNull();

      // Contract is still fully rendered
      const text = container.textContent;
      expect(text).toContain('fun_drive');
      expect(text).toContain('scenic: 0.8');
      expect(text).toContain('weather_checked');
    });

    it('map section has independent region role (R4.2)', () => {
      createInspector({ container });

      const mapSection = container.querySelector('.inspector__map-section');
      expect(mapSection.getAttribute('role')).toBe('region');
      expect(mapSection.getAttribute('aria-label')).toBe('Route map');
    });

    it('cleans up previous map instance when new contract is set', () => {
      const destroyFn = vi.fn();
      const mockMapFn = vi.fn().mockReturnValue({ destroy: destroyFn });
      const inspector = createInspector({ container, createMapFn: mockMapFn });

      inspector.setContract(MOCK_CONTRACT);
      expect(destroyFn).not.toHaveBeenCalled();

      inspector.setContract(MOCK_CONTRACT);
      expect(destroyFn).toHaveBeenCalledTimes(1);
    });
  });

  describe('Structured error display (R4.3)', () => {
    it('renders the full structured error', () => {
      const inspector = createInspector({ container });
      inspector.setError(MOCK_ERROR);

      const errorContent = container.querySelector('.inspector__error-content');
      expect(errorContent).not.toBeNull();

      const text = errorContent.textContent;
      expect(text).toContain('No route found');
      expect(text).toContain('ROUTE_NOT_FOUND');
      expect(text).toContain('destination unreachable');
      expect(text).toContain('attempted_iterations');
    });

    it('shows error section with role="alert"', () => {
      const inspector = createInspector({ container });
      inspector.setError(MOCK_ERROR);

      const errorSection = container.querySelector('.inspector__error-section');
      expect(errorSection.hidden).toBe(false);
      expect(errorSection.getAttribute('role')).toBe('alert');
    });

    it('hides error section when error is null', () => {
      const inspector = createInspector({ container });
      inspector.setError(MOCK_ERROR);
      inspector.setError(null);

      const errorSection = container.querySelector('.inspector__error-section');
      expect(errorSection.hidden).toBe(true);
    });

    it('clears error when a valid contract is set', () => {
      const inspector = createInspector({ container });
      inspector.setError(MOCK_ERROR);
      inspector.setContract(MOCK_CONTRACT);

      const errorSection = container.querySelector('.inspector__error-section');
      expect(errorSection.hidden).toBe(true);
    });

    it('renders network errors in full', () => {
      const networkError = {
        error: 'Network timeout',
        type: 'network',
        raw: { message: 'Network timeout' },
      };
      const inspector = createInspector({ container });
      inspector.setError(networkError);

      const text = container.querySelector('.inspector__error-content').textContent;
      expect(text).toContain('Network timeout');
      expect(text).toContain('network');
    });

    it('both map error and routing error can display simultaneously (R4.3)', () => {
      const mockMapFn = vi.fn().mockImplementation(() => {
        throw new Error('API unavailable');
      });
      const inspector = createInspector({ container, createMapFn: mockMapFn });

      // Set contract (map will fail) then set error
      inspector.setContract(MOCK_CONTRACT);
      inspector.setError(MOCK_ERROR);

      // Map shows its error
      const mapError = container.querySelector('.inspector__map-error');
      expect(mapError).not.toBeNull();
      expect(mapError.textContent).toContain('API unavailable');

      // Routing error is also shown
      const errorSection = container.querySelector('.inspector__error-section');
      expect(errorSection.hidden).toBe(false);
      expect(errorSection.textContent).toContain('ROUTE_NOT_FOUND');
    });
  });

  describe('destroy', () => {
    it('removes the inspector from the DOM', () => {
      const inspector = createInspector({ container });

      inspector.destroy();

      expect(container.querySelector('.inspector')).toBeNull();
    });

    it('cleans up map instance on destroy', () => {
      const destroyFn = vi.fn();
      const mockMapFn = vi.fn().mockReturnValue({ destroy: destroyFn });
      const inspector = createInspector({ container, createMapFn: mockMapFn });

      inspector.setContract(MOCK_CONTRACT);
      inspector.destroy();

      expect(destroyFn).toHaveBeenCalled();
    });
  });
});
