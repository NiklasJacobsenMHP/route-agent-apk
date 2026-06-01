/**
 * Debug View — Integration / Cross-Cutting Correctness Property Tests
 *
 * Exercises the correctness properties from the design document across all
 * debug view components working together.
 *
 * Validates: Requirements R3.2, R4.1, R4.3, R5.2, R6.1, R6.2, R6.3, R6.4
 * Design: Correctness Properties
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';
import { createDebugShell } from './DebugShell.js';
import { createDebugRouteController, mergeOverrides } from './DebugRouteController.js';
import { createInspector } from './Inspector.js';
import { applyPreset, getBuiltInPresets } from './ScenarioPresets.js';
import { createLocationOverride } from './LocationOverride.js';
import { createWeatherOverride } from './WeatherOverride.js';
import { createTelemetryOverride } from './TelemetryOverride.js';

// ============================================================================
// 1. Badge + Banner Integrity (R6.1, R6.2)
//    Every active override shows a badge and the global banner appears iff
//    any override is active.
// ============================================================================

describe('Badge + banner integrity (R6.1, R6.2)', () => {
  let container;
  let store;
  let shell;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    store = createOverrideStore();
    shell = createDebugShell(container, store);
  });

  afterEach(() => {
    shell.destroy();
    container.remove();
  });

  it('banner is hidden when no overrides are active', () => {
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(true);
  });

  it('banner appears when location override is set', () => {
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);
  });

  it('banner appears when weather override is set', () => {
    store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);
  });

  it('banner appears when telemetry override is set', () => {
    store.setTelemetry({ mode: 'absent', simulated: true });
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);
  });

  it('location badge is visible when location override is active', () => {
    const locContainer = document.createElement('div');
    shell.overrideRegion.appendChild(locContainer);
    const loc = createLocationOverride(locContainer, store);

    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    const badge = locContainer.querySelector('.location-override__badge');
    expect(badge.hidden).toBe(false);

    loc.destroy();
  });

  it('weather badge is visible when weather override is active', () => {
    const wxContainer = document.createElement('div');
    shell.overrideRegion.appendChild(wxContainer);
    const wx = createWeatherOverride(wxContainer, store);

    store.setWeather({ category: 'moderate', segment: { start: 0, end: 0.5 }, simulated: true });
    const badge = wxContainer.querySelector('.weather-override__badge');
    expect(badge.hidden).toBe(false);

    wx.destroy();
  });

  it('telemetry badge is visible when telemetry override is active', () => {
    const telContainer = document.createElement('div');
    shell.overrideRegion.appendChild(telContainer);
    const tel = createTelemetryOverride(telContainer, store);

    store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 20, simulated: true });
    const badge = telContainer.querySelector('.telemetry-override__badge');
    expect(badge.hidden).toBe(false);

    tel.destroy();
  });

  it('all three badges visible when all overrides are active simultaneously', () => {
    const locContainer = document.createElement('div');
    const wxContainer = document.createElement('div');
    const telContainer = document.createElement('div');
    shell.overrideRegion.appendChild(locContainer);
    shell.overrideRegion.appendChild(wxContainer);
    shell.overrideRegion.appendChild(telContainer);

    const loc = createLocationOverride(locContainer, store);
    const wx = createWeatherOverride(wxContainer, store);
    const tel = createTelemetryOverride(telContainer, store);

    store.setLocation({ place: { lat: 52.52, lng: 13.4 }, simulated: true });
    store.setWeather({ category: 'severe', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'absent', simulated: true });

    expect(locContainer.querySelector('.location-override__badge').hidden).toBe(false);
    expect(wxContainer.querySelector('.weather-override__badge').hidden).toBe(false);
    expect(telContainer.querySelector('.telemetry-override__badge').hidden).toBe(false);

    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);

    loc.destroy();
    wx.destroy();
    tel.destroy();
  });

  it('banner hidden iff store.active() is empty (biconditional)', () => {
    const banner = container.querySelector('.debug-shell__banner');

    // No overrides → hidden
    expect(store.active()).toEqual([]);
    expect(banner.hidden).toBe(true);

    // Add one → visible
    store.setWeather({ category: 'low', segment: { start: 0, end: 1 }, simulated: true });
    expect(store.active().length).toBeGreaterThan(0);
    expect(banner.hidden).toBe(false);

    // Clear it → hidden again
    store.clearWeather();
    expect(store.active()).toEqual([]);
    expect(banner.hidden).toBe(true);
  });
});

// ============================================================================
// 2. Clear-All (R6.4)
//    Clear-all returns to a fully real configuration with banner removed.
// ============================================================================

describe('Clear-all returns to real config (R6.4)', () => {
  let container;
  let store;
  let shell;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    store = createOverrideStore();
    shell = createDebugShell(container, store);
  });

  afterEach(() => {
    shell.destroy();
    container.remove();
  });

  it('clearAll removes all overrides and hides the banner', () => {
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);

    store.clearAll();

    expect(store.active()).toEqual([]);
    expect(store.getLocation()).toBeUndefined();
    expect(store.getWeather()).toBeUndefined();
    expect(store.getTelemetry()).toBeUndefined();
    expect(banner.hidden).toBe(true);
  });

  it('clearAll via banner button removes all overrides', () => {
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setTelemetry({ mode: 'absent', simulated: true });

    const clearBtn = container.querySelector('.debug-shell__clear-btn');
    clearBtn.click();

    expect(store.active()).toEqual([]);
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(true);
  });

  it('clearAll hides all override badges', () => {
    const locContainer = document.createElement('div');
    const telContainer = document.createElement('div');
    shell.overrideRegion.appendChild(locContainer);
    shell.overrideRegion.appendChild(telContainer);

    const loc = createLocationOverride(locContainer, store);
    const tel = createTelemetryOverride(telContainer, store);

    store.setLocation({ place: { lat: 52.52, lng: 13.4 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 70, tire_temp_c: 25, simulated: true });

    // Badges visible
    expect(locContainer.querySelector('.location-override__badge').hidden).toBe(false);
    expect(telContainer.querySelector('.telemetry-override__badge').hidden).toBe(false);

    store.clearAll();

    // Badges hidden
    expect(locContainer.querySelector('.location-override__badge').hidden).toBe(true);
    expect(telContainer.querySelector('.telemetry-override__badge').hidden).toBe(true);

    loc.destroy();
    tel.destroy();
  });

  it('after clearAll, mergeOverrides produces an unmodified request', () => {
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

    store.clearAll();

    const baseRequest = { origin: 'Berlin', destination: 'Munich' };
    const { mergedPayload, appliedOverrides } = mergeOverrides(baseRequest, store);

    expect(appliedOverrides).toEqual([]);
    expect(mergedPayload).toEqual(baseRequest);
  });
});

// ============================================================================
// 3. Telemetry Absent (R3.2)
//    Telemetry "absent" mode yields a no-telemetry request
//    (exercises thermal_checked=false).
// ============================================================================

describe('Telemetry absent mode (R3.2)', () => {
  let store;

  beforeEach(() => {
    store = createOverrideStore();
  });

  it('absent mode sets telemetry to null and telemetry_absent flag in request', () => {
    store.setTelemetry({ mode: 'absent', simulated: true });

    const baseRequest = { origin: 'Berlin', destination: 'Munich' };
    const { mergedPayload } = mergeOverrides(baseRequest, store);

    expect(mergedPayload.telemetry).toBeNull();
    expect(mergedPayload.telemetry_absent).toBe(true);
    expect(mergedPayload.telemetry_simulated).toBe(true);
  });

  it('absent mode produces a request with no temperature data', () => {
    store.setTelemetry({ mode: 'absent', simulated: true });

    const baseRequest = { origin: 'A', destination: 'B' };
    const { mergedPayload } = mergeOverrides(baseRequest, store);

    // No temperature fields should be present
    expect(mergedPayload.telemetry).toBeNull();
    expect(mergedPayload).not.toHaveProperty('engine_temp_c');
    expect(mergedPayload).not.toHaveProperty('tire_temp_c');
    expect(mergedPayload).not.toHaveProperty('ambient_temp_c');
  });

  it('absent mode through controller produces thermal_checked=false in response', async () => {
    store.setTelemetry({ mode: 'absent', simulated: true });

    const mockResponse = {
      thermal_checked: false,
      weather_checked: true,
      shaping: { scores: { scenic: 0.5 }, weights: { scenic: 1 }, intent: 'fun', iterations: 1 },
      advisories: [],
    };

    let capturedPayload = null;
    const invokeFn = vi.fn(async (payload) => {
      capturedPayload = payload;
      return mockResponse;
    });

    let receivedContract = null;
    const controller = createDebugRouteController({
      overrideStore: store,
      onContract: (c) => { receivedContract = c; },
      onError: () => {},
      invokeFn,
    });

    await controller.submit({ origin: 'Berlin', destination: 'Munich' });

    // The request sent to the agent has null telemetry
    expect(capturedPayload.telemetry).toBeNull();
    expect(capturedPayload.telemetry_absent).toBe(true);

    // The response reflects thermal_checked=false
    expect(receivedContract.thermal_checked).toBe(false);

    controller.destroy();
  });
});

// ============================================================================
// 4. Inputs Not Behavior (R6.3)
//    A simulated run and a real run with identical effective inputs produce
//    identical contracts (the agent is called with the same payload).
// ============================================================================

describe('Inputs not behavior (R6.3)', () => {
  it('simulated and real runs with same effective inputs call agent with same payload', async () => {
    const store = createOverrideStore();
    const capturedPayloads = [];

    const mockResponse = {
      shaping: { scores: { scenic: 0.8 }, weights: { scenic: 1.2 }, intent: 'fun', iterations: 3 },
      advisories: [{ type: 'weather', message: 'Rain expected' }],
      weather_checked: true,
      thermal_checked: true,
    };

    const invokeFn = vi.fn(async (payload) => {
      capturedPayloads.push(JSON.parse(JSON.stringify(payload)));
      return JSON.parse(JSON.stringify(mockResponse));
    });

    const contracts = [];
    const controller = createDebugRouteController({
      overrideStore: store,
      onContract: (c) => { contracts.push(c); },
      onError: () => {},
      invokeFn,
    });

    // Real run: no overrides, supply origin directly
    await controller.submit({
      origin: '48.13,11.58',
      destination: 'Munich',
      telemetry: { engine_temp_c: 80, tire_temp_c: 30 },
    });

    // Simulated run: overrides produce the same effective inputs
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

    await controller.submit({ destination: 'Munich' });

    // Both calls should produce the same origin and telemetry in the payload
    expect(capturedPayloads[0].origin).toBe('48.13,11.58');
    expect(capturedPayloads[1].origin).toBe('48.13,11.58');
    expect(capturedPayloads[0].destination).toBe('Munich');
    expect(capturedPayloads[1].destination).toBe('Munich');

    // Both produce identical contracts from the agent
    expect(contracts[0]).toEqual(contracts[1]);

    controller.destroy();
  });

  it('overrides only affect request payload, not agent logic', async () => {
    const store = createOverrideStore();
    store.setWeather({ category: 'severe', segment: { start: 0, end: 1 }, simulated: true });

    let receivedPayload = null;
    const invokeFn = vi.fn(async (payload) => {
      receivedPayload = payload;
      return { shaping: { intent: 'fun' }, advisories: [], weather_checked: true };
    });

    const controller = createDebugRouteController({
      overrideStore: store,
      onContract: () => {},
      onError: () => {},
      invokeFn,
    });

    await controller.submit({ origin: 'Berlin', destination: 'Munich' });

    // Weather override is in the payload as an input
    expect(receivedPayload.weather_override).toEqual({
      category: 'severe',
      segment: { start: 0, end: 1 },
    });
    expect(receivedPayload.weather_simulated).toBe(true);

    // The invokeFn was called exactly once with the merged payload
    // (no additional internal manipulation)
    expect(invokeFn).toHaveBeenCalledTimes(1);
    expect(invokeFn).toHaveBeenCalledWith(receivedPayload);

    controller.destroy();
  });
});

// ============================================================================
// 5. Inspector Full Disclosure (R4.1, R4.3)
//    Inspector renders all internal fields and full structured errors.
// ============================================================================

describe('Inspector full disclosure (R4.1, R4.3)', () => {
  let container;
  let inspector;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    inspector = createInspector({ container });
  });

  afterEach(() => {
    inspector.destroy();
    container.remove();
  });

  it('renders all internal shaping fields (scores, weights, intent, assumed_default, iterations, degraded)', () => {
    const contract = {
      shaping: {
        scores: { scenic: 0.92, speed: 0.45, curvature: 0.78 },
        weights: { scenic: 1.5, speed: 0.8, curvature: 1.2 },
        intent: 'fun',
        assumed_default: false,
        iterations: 4,
        degraded: false,
      },
      advisories: [],
      weather_checked: true,
      thermal_checked: true,
      warmup_waypoint: null,
    };

    inspector.setContract(contract);

    const text = container.textContent;
    // All shaping fields present
    expect(text).toContain('scenic');
    expect(text).toContain('0.92');
    expect(text).toContain('1.5');
    expect(text).toContain('fun');
    expect(text).toContain('false'); // assumed_default or degraded
    expect(text).toContain('4'); // iterations
  });

  it('renders flags: weather_checked, thermal_checked, warmup_waypoint', () => {
    const contract = {
      shaping: { scores: {}, weights: {}, intent: 'efficient', iterations: 1 },
      advisories: [],
      weather_checked: false,
      thermal_checked: true,
      warmup_waypoint: { lat: 48.1, lng: 11.5, name: 'Warmup Stop' },
    };

    inspector.setContract(contract);

    const text = container.textContent;
    expect(text).toContain('weather_checked');
    expect(text).toContain('thermal_checked');
    expect(text).toContain('warmup_waypoint');
    expect(text).toContain('Warmup Stop');
  });

  it('renders advisories in full', () => {
    const contract = {
      shaping: { scores: {}, weights: {}, intent: 'fun', iterations: 2 },
      advisories: [
        { type: 'weather', message: 'Heavy rain on segment 0.2–0.8' },
        { type: 'thermal', message: 'Cold tires detected, warmup waypoint added' },
      ],
      weather_checked: true,
      thermal_checked: true,
      warmup_waypoint: null,
    };

    inspector.setContract(contract);

    const text = container.textContent;
    expect(text).toContain('Heavy rain on segment 0.2–0.8');
    expect(text).toContain('Cold tires detected, warmup waypoint added');
  });

  it('renders full structured error without hiding detail (R4.3)', () => {
    const error = {
      error: 'ROUTING_FAILED',
      type: 'agent_error',
      code: 503,
      details: {
        reason: 'Weather service timeout',
        retry_after_ms: 5000,
        internal_trace_id: 'abc-123-def',
      },
    };

    inspector.setError(error);

    const text = container.textContent;
    expect(text).toContain('ROUTING_FAILED');
    expect(text).toContain('agent_error');
    expect(text).toContain('503');
    expect(text).toContain('Weather service timeout');
    expect(text).toContain('5000');
    expect(text).toContain('abc-123-def');
  });

  it('inspector is marked as developer-only content (R4.4)', () => {
    const devPanel = container.querySelector('[data-developer-panel="true"]');
    expect(devPanel).not.toBeNull();

    const devBadge = container.querySelector('.inspector__dev-badge');
    expect(devBadge).not.toBeNull();
    expect(devBadge.textContent).toContain('DEVELOPER');
  });

  it('error display does not suppress inspector visibility', () => {
    const error = { error: 'TIMEOUT', type: 'network' };
    inspector.setError(error);

    // Inspector root is still in the DOM and visible
    const root = container.querySelector('.inspector');
    expect(root).not.toBeNull();
    expect(root.hidden).toBeFalsy();

    // Error section is visible
    const errorSection = container.querySelector('.inspector__error-section');
    expect(errorSection.hidden).toBe(false);
  });
});

// ============================================================================
// 6. Presets (R5.2)
//    Presets apply all overrides at once with badges shown.
// ============================================================================

describe('Presets apply all overrides at once (R5.2)', () => {
  let container;
  let store;
  let shell;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    store = createOverrideStore();
    shell = createDebugShell(container, store);
  });

  afterEach(() => {
    shell.destroy();
    container.remove();
  });

  it('applying "Cold tires on a fun route" preset sets telemetry override', () => {
    const presets = getBuiltInPresets();
    const coldTires = presets.find(p => p.name.includes('Cold tires'));

    applyPreset(coldTires, store);

    expect(store.active()).toContain('telemetry');
    const tel = store.getTelemetry();
    expect(tel.mode).toBe('values');
    expect(tel.engine_temp_c).toBe(40);
    expect(tel.tire_temp_c).toBe(10);
    expect(tel.simulated).toBe(true);
  });

  it('applying "Rain on a fun route" preset sets weather override', () => {
    const presets = getBuiltInPresets();
    const rain = presets.find(p => p.name.includes('Rain'));

    applyPreset(rain, store);

    expect(store.active()).toContain('weather');
    const wx = store.getWeather();
    expect(wx.category).toBe('high');
    expect(wx.simulated).toBe(true);
  });

  it('applying "Missing telemetry" preset sets absent mode', () => {
    const presets = getBuiltInPresets();
    const missing = presets.find(p => p.name.includes('Missing telemetry'));

    applyPreset(missing, store);

    expect(store.active()).toContain('telemetry');
    const tel = store.getTelemetry();
    expect(tel.mode).toBe('absent');
    expect(tel.simulated).toBe(true);
  });

  it('preset application shows global banner', () => {
    const presets = getBuiltInPresets();
    const coldTires = presets.find(p => p.name.includes('Cold tires'));

    applyPreset(coldTires, store);

    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(false);
  });

  it('preset clears previous overrides before applying new ones', () => {
    // Set a location override first
    store.setLocation({ place: { lat: 52.52, lng: 13.4 }, simulated: true });
    expect(store.active()).toContain('location');

    // Apply a preset that only has telemetry
    const presets = getBuiltInPresets();
    const missing = presets.find(p => p.name.includes('Missing telemetry'));
    applyPreset(missing, store);

    // Location should be cleared (preset does clearAll first)
    expect(store.active()).not.toContain('location');
    expect(store.active()).toContain('telemetry');
  });

  it('applying "Non-fun route" preset results in no overrides (empty overrides object)', () => {
    const presets = getBuiltInPresets();
    const nonFun = presets.find(p => p.name.includes('Non-fun'));

    // Set something first
    store.setTelemetry({ mode: 'absent', simulated: true });

    applyPreset(nonFun, store);

    // Non-fun preset has empty overrides — all cleared
    expect(store.active()).toEqual([]);
    const banner = container.querySelector('.debug-shell__banner');
    expect(banner.hidden).toBe(true);
  });
});

// ============================================================================
// 7. No Storage (R5.4, R6)
//    Assert no browser storage usage (no localStorage, sessionStorage,
//    cookies, IndexedDB).
// ============================================================================

describe('No browser storage usage (R5.4)', () => {
  let localStorageSpy;
  let sessionStorageSpy;
  let cookieSpy;

  beforeEach(() => {
    localStorageSpy = {
      getItem: vi.spyOn(Storage.prototype, 'getItem'),
      setItem: vi.spyOn(Storage.prototype, 'setItem'),
      removeItem: vi.spyOn(Storage.prototype, 'removeItem'),
      clear: vi.spyOn(Storage.prototype, 'clear'),
    };
    sessionStorageSpy = localStorageSpy; // Same prototype in jsdom
    cookieSpy = vi.spyOn(Document.prototype, 'cookie', 'set');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('OverrideStore does not use any browser storage', () => {
    const store = createOverrideStore();

    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });
    store.clearAll();

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(localStorageSpy.clear).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();
  });

  it('DebugShell does not use any browser storage', () => {
    const container = document.createElement('div');
    const store = createOverrideStore();
    const shell = createDebugShell(container, store);

    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.clearAll();

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();

    shell.destroy();
  });

  it('ScenarioPresets does not persist to browser storage', () => {
    const container = document.createElement('div');
    const store = createOverrideStore();

    const presets = getBuiltInPresets();
    applyPreset(presets[0], store);
    applyPreset(presets[1], store);
    store.clearAll();

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();
  });

  it('DebugRouteController does not use browser storage', async () => {
    const store = createOverrideStore();
    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

    const invokeFn = vi.fn(async () => ({
      shaping: { scores: {}, weights: {}, intent: 'fun', iterations: 1 },
      advisories: [],
      weather_checked: true,
      thermal_checked: true,
    }));

    const controller = createDebugRouteController({
      overrideStore: store,
      onContract: () => {},
      onError: () => {},
      invokeFn,
    });

    await controller.submit({ destination: 'Munich' });

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();

    controller.destroy();
  });

  it('Inspector does not use browser storage', () => {
    const container = document.createElement('div');
    const inspector = createInspector({ container });

    inspector.setContract({
      shaping: { scores: { scenic: 0.9 }, weights: { scenic: 1 }, intent: 'fun', iterations: 2 },
      advisories: [{ type: 'info', message: 'test' }],
      weather_checked: true,
      thermal_checked: true,
      warmup_waypoint: null,
    });

    inspector.setError({ error: 'TEST', type: 'test' });

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();

    inspector.destroy();
  });

  it('override editors do not use browser storage', () => {
    const store = createOverrideStore();
    const locContainer = document.createElement('div');
    const wxContainer = document.createElement('div');
    const telContainer = document.createElement('div');

    const loc = createLocationOverride(locContainer, store);
    const wx = createWeatherOverride(wxContainer, store);
    const tel = createTelemetryOverride(telContainer, store);

    store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
    store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });
    store.clearAll();

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(cookieSpy).not.toHaveBeenCalled();

    loc.destroy();
    wx.destroy();
    tel.destroy();
  });
});
