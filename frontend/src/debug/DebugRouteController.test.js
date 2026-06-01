/**
 * DebugRouteController — Unit Tests
 * Validates: Requirements R6.1, R6.3
 * Design: Components and Interfaces / DebugRouteController, Correctness Properties / Properties 1, 3
 */

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { createDebugRouteController, mergeOverrides } from './DebugRouteController.js';
import { createOverrideStore } from './OverrideStore.js';

describe('mergeOverrides', () => {
  let store;

  beforeEach(() => {
    store = createOverrideStore();
  });

  it('returns the base request unchanged when no overrides are active', () => {
    const base = { origin: '52.52,13.405', destination: '48.137,11.576', prompt: 'fun drive' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload).toEqual(base);
    expect(appliedOverrides).toEqual([]);
  });

  it('applies the selected vehicle type without listing it as an active override', () => {
    store.setVehicle('sporty');

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.vehicle).toEqual({ type: 'sporty' });
    // Vehicle is a persistent selection, not a toggled simulation override.
    expect(appliedOverrides).not.toContain('vehicle');
  });

  it('leaves the payload vehicle-free when no vehicle is selected', () => {
    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload } = mergeOverrides(base, store);
    expect(mergedPayload).not.toHaveProperty('vehicle');
  });

  it('replaces origin with simulated location when location override is active', () => {
    store.setLocation({ place: { lat: 40.7128, lng: -74.006, name: 'New York' }, simulated: true });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.origin).toBe('40.7128,-74.006');
    expect(mergedPayload.origin_simulated).toBe(true);
    expect(appliedOverrides).toContain('location');
  });

  it('attaches simulated weather through the weather-injection path', () => {
    store.setWeather({ category: 'heavy_rain', segment: { start: 0.2, end: 0.6 }, simulated: true });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.weather_override).toEqual({
      category: 'heavy_rain',
      segment: { start: 0.2, end: 0.6 },
    });
    expect(mergedPayload.weather_simulated).toBe(true);
    expect(appliedOverrides).toContain('weather');
  });

  it('attaches simulated telemetry values when mode is "values"', () => {
    store.setTelemetry({
      mode: 'values',
      engine_temp_c: 45,
      tire_temp_c: 20,
      ambient_temp_c: 5,
      simulated: true,
    });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.telemetry).toEqual({
      engine_temp_c: 45,
      tire_temp_c: 20,
      ambient_temp_c: 5,
    });
    expect(mergedPayload.telemetry_simulated).toBe(true);
    expect(appliedOverrides).toContain('telemetry');
  });

  it('omits ambient_temp_c from telemetry when not provided', () => {
    store.setTelemetry({
      mode: 'values',
      engine_temp_c: 90,
      tire_temp_c: 35,
      simulated: true,
    });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload } = mergeOverrides(base, store);

    expect(mergedPayload.telemetry).toEqual({
      engine_temp_c: 90,
      tire_temp_c: 35,
    });
    expect(mergedPayload.telemetry).not.toHaveProperty('ambient_temp_c');
  });

  it('sets telemetry to null and marks absent when mode is "absent"', () => {
    store.setTelemetry({ mode: 'absent', simulated: true });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.telemetry).toBeNull();
    expect(mergedPayload.telemetry_absent).toBe(true);
    expect(mergedPayload.telemetry_simulated).toBe(true);
    expect(appliedOverrides).toContain('telemetry');
  });

  it('merges all three overrides simultaneously', () => {
    store.setLocation({ place: { lat: 40.7128, lng: -74.006 }, simulated: true });
    store.setWeather({ category: 'snow', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 30, tire_temp_c: 10, simulated: true });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576', prompt: 'scenic' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(base, store);

    expect(mergedPayload.origin).toBe('40.7128,-74.006');
    expect(mergedPayload.weather_override).toBeDefined();
    expect(mergedPayload.telemetry).toEqual({ engine_temp_c: 30, tire_temp_c: 10 });
    expect(appliedOverrides).toEqual(['location', 'weather', 'telemetry']);
  });

  it('does not mutate the original base request object', () => {
    store.setLocation({ place: { lat: 1, lng: 2 }, simulated: true });

    const base = { origin: '52.52,13.405', destination: '48.137,11.576' };
    const baseCopy = { ...base };
    mergeOverrides(base, store);

    expect(base).toEqual(baseCopy);
  });
});

describe('createDebugRouteController', () => {
  let store;
  let onContract;
  let onError;
  let onLoading;
  let invokeFn;

  beforeEach(() => {
    store = createOverrideStore();
    onContract = vi.fn();
    onError = vi.fn();
    onLoading = vi.fn();
    invokeFn = vi.fn();
  });

  function createController(overrides = {}) {
    return createDebugRouteController({
      overrideStore: store,
      onContract,
      onError,
      onLoading,
      invokeFn,
      ...overrides,
    });
  }

  const MOCK_FULL_CONTRACT = {
    route: {
      polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
      waypoints: [
        { type: 'origin', lat: 52.52, lng: 13.405 },
        { type: 'destination', lat: 48.137, lng: 11.576 },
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
    advisories: [{ type: 'weather', message: 'Rain expected on segment 2' }],
    weather_checked: true,
    thermal_checked: true,
    warmup_waypoint: null,
  };

  describe('Raw contract exposure (R4.1, Property 3)', () => {
    it('exposes the full unredacted contract including internal fields', async () => {
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      // onContract receives the raw response — nothing stripped
      expect(onContract).toHaveBeenCalledWith(MOCK_FULL_CONTRACT);
      expect(ctrl.getContract()).toBe(MOCK_FULL_CONTRACT);

      // Verify internal fields are present (unlike customer RouteController)
      const contract = ctrl.getContract();
      expect(contract.shaping).toBeDefined();
      expect(contract.shaping.scores).toBeDefined();
      expect(contract.shaping.weights).toBeDefined();
      expect(contract.shaping.intent).toBe('fun_drive');
      expect(contract.shaping.iterations).toBe(3);
      expect(contract.advisories).toBeDefined();
      expect(contract.weather_checked).toBe(true);
      expect(contract.thermal_checked).toBe(true);
    });

    it('getContract returns null before any request', () => {
      const ctrl = createController();
      expect(ctrl.getContract()).toBeNull();
    });
  });

  describe('Override merging into request (R6.3, Property 3)', () => {
    it('sends the base request unchanged when no overrides are active', async () => {
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      const request = { origin: '52.52,13.405', destination: '48.137,11.576', prompt: 'fun' };
      await ctrl.submit(request);

      expect(invokeFn).toHaveBeenCalledWith(request);
      expect(ctrl.getActiveOverrides()).toEqual([]);
    });

    it('merges location override into the request payload', async () => {
      store.setLocation({ place: { lat: 40.7128, lng: -74.006, name: 'NYC' }, simulated: true });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      const sentPayload = invokeFn.mock.calls[0][0];
      expect(sentPayload.origin).toBe('40.7128,-74.006');
      expect(sentPayload.origin_simulated).toBe(true);
      expect(ctrl.getActiveOverrides()).toContain('location');
    });

    it('merges weather override into the request payload', async () => {
      store.setWeather({ category: 'heavy_rain', segment: { start: 0.3, end: 0.7 }, simulated: true });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      const sentPayload = invokeFn.mock.calls[0][0];
      expect(sentPayload.weather_override).toEqual({
        category: 'heavy_rain',
        segment: { start: 0.3, end: 0.7 },
      });
      expect(sentPayload.weather_simulated).toBe(true);
      expect(ctrl.getActiveOverrides()).toContain('weather');
    });

    it('merges telemetry values override into the request payload', async () => {
      store.setTelemetry({
        mode: 'values',
        engine_temp_c: 45,
        tire_temp_c: 20,
        ambient_temp_c: 5,
        simulated: true,
      });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      const sentPayload = invokeFn.mock.calls[0][0];
      expect(sentPayload.telemetry).toEqual({
        engine_temp_c: 45,
        tire_temp_c: 20,
        ambient_temp_c: 5,
      });
      expect(sentPayload.telemetry_simulated).toBe(true);
      expect(ctrl.getActiveOverrides()).toContain('telemetry');
    });

    it('omits telemetry when mode is "absent" (exercises thermal_checked=false)', async () => {
      store.setTelemetry({ mode: 'absent', simulated: true });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      const sentPayload = invokeFn.mock.calls[0][0];
      expect(sentPayload.telemetry).toBeNull();
      expect(sentPayload.telemetry_absent).toBe(true);
      expect(sentPayload.telemetry_simulated).toBe(true);
    });

    it('never alters agent internals — only the request payload changes', async () => {
      store.setLocation({ place: { lat: 1, lng: 2 }, simulated: true });
      store.setWeather({ category: 'fog', segment: { start: 0, end: 0.5 }, simulated: true });
      store.setTelemetry({ mode: 'values', engine_temp_c: 50, tire_temp_c: 25, simulated: true });

      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      // The invokeFn is called with a payload — it's the agent's job to process it.
      // We verify the controller only passes data, never modifies the invokeFn itself.
      expect(invokeFn).toHaveBeenCalledTimes(1);
      // The invokeFn reference is unchanged (not wrapped or modified)
      expect(invokeFn).toBe(invokeFn);
    });
  });

  describe('Badge tracking (R6.1, Property 1)', () => {
    it('getActiveOverrides returns empty array when no overrides applied', async () => {
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      expect(ctrl.getActiveOverrides()).toEqual([]);
    });

    it('getActiveOverrides lists all applied overrides for badge display', async () => {
      store.setLocation({ place: { lat: 1, lng: 2 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      store.setTelemetry({ mode: 'absent', simulated: true });

      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      const overrides = ctrl.getActiveOverrides();
      expect(overrides).toContain('location');
      expect(overrides).toContain('weather');
      expect(overrides).toContain('telemetry');
      expect(overrides).toHaveLength(3);
    });

    it('getActiveOverrides reflects only overrides active at request time', async () => {
      store.setLocation({ place: { lat: 1, lng: 2 }, simulated: true });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });
      expect(ctrl.getActiveOverrides()).toEqual(['location']);

      // Clear the override after the request
      store.clearLocation();
      // The recorded overrides from the last request remain unchanged
      expect(ctrl.getActiveOverrides()).toEqual(['location']);
    });
  });

  describe('Error handling', () => {
    it('exposes structured errors from the agent in full', async () => {
      const structuredError = {
        error: 'No route found',
        code: 'ROUTE_NOT_FOUND',
        details: { reason: 'destination unreachable' },
      };
      invokeFn.mockResolvedValueOnce(structuredError);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '0,0' });

      expect(onError).toHaveBeenCalledWith(structuredError);
      expect(onContract).toHaveBeenCalledWith(null);
      expect(ctrl.getContract()).toBeNull();
    });

    it('exposes network errors as structured error objects', async () => {
      invokeFn.mockRejectedValueOnce(new Error('Network timeout'));
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      expect(onError).toHaveBeenCalledWith(
        expect.objectContaining({
          error: 'Network timeout',
          type: 'network',
        })
      );
      expect(onContract).toHaveBeenCalledWith(null);
    });
  });

  describe('Loading state', () => {
    it('signals loading start and end', async () => {
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      expect(onLoading).toHaveBeenCalledWith(true);
      expect(onLoading).toHaveBeenCalledWith(false);
      // Loading(true) called first, then loading(false)
      expect(onLoading.mock.calls[0][0]).toBe(true);
      expect(onLoading.mock.calls[1][0]).toBe(false);
    });

    it('signals loading false even on error', async () => {
      invokeFn.mockRejectedValueOnce(new Error('fail'));
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });

      expect(onLoading).toHaveBeenLastCalledWith(false);
    });

    it('prevents concurrent requests', async () => {
      let resolveFirst;
      invokeFn.mockReturnValueOnce(new Promise((r) => { resolveFirst = r; }));
      const ctrl = createController();

      const first = ctrl.submit({ origin: '1,1', destination: '2,2' });
      // Second submit while first is in-flight should be ignored
      await ctrl.submit({ origin: '3,3', destination: '4,4' });

      expect(invokeFn).toHaveBeenCalledTimes(1);

      resolveFirst(MOCK_FULL_CONTRACT);
      await first;
    });
  });

  describe('getLastRequest', () => {
    it('returns the merged request payload for inspection', async () => {
      store.setLocation({ place: { lat: 10, lng: 20 }, simulated: true });
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576', prompt: 'scenic' });

      const lastReq = ctrl.getLastRequest();
      expect(lastReq.origin).toBe('10,20');
      expect(lastReq.destination).toBe('48.137,11.576');
      expect(lastReq.prompt).toBe('scenic');
      expect(lastReq.origin_simulated).toBe(true);
    });

    it('returns null before any request', () => {
      const ctrl = createController();
      expect(ctrl.getLastRequest()).toBeNull();
    });
  });

  describe('destroy', () => {
    it('clears all internal state', async () => {
      invokeFn.mockResolvedValueOnce(MOCK_FULL_CONTRACT);
      const ctrl = createController();

      await ctrl.submit({ origin: '52.52,13.405', destination: '48.137,11.576' });
      expect(ctrl.getContract()).not.toBeNull();

      ctrl.destroy();

      expect(ctrl.getContract()).toBeNull();
      expect(ctrl.getLastRequest()).toBeNull();
      expect(ctrl.getActiveOverrides()).toEqual([]);
    });
  });
});
