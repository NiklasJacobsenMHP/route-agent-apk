/**
 * ScenarioPresets — Unit Tests
 * Validates: Requirements R5.1, R5.2, R5.3, R5.4
 * Design: Data Models / Scenario preset
 */

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { JSDOM } from 'jsdom';
import { createOverrideStore } from './OverrideStore.js';
import {
  getBuiltInPresets,
  assemblePreset,
  applyPreset,
  createScenarioPresets,
} from './ScenarioPresets.js';

describe('ScenarioPresets', () => {
  let store;
  let dom;
  let document;
  let container;

  beforeEach(() => {
    dom = new JSDOM('<!DOCTYPE html><html><body><div id="root"></div></body></html>');
    document = dom.window.document;
    global.document = document;
    container = document.getElementById('root');
    store = createOverrideStore();
  });

  describe('getBuiltInPresets (R5.3)', () => {
    it('returns four built-in presets', () => {
      const presets = getBuiltInPresets();
      expect(presets).toHaveLength(4);
    });

    it('includes "Cold tires on a fun route" with low tire temp and fun intent', () => {
      const presets = getBuiltInPresets();
      const cold = presets.find((p) => p.name === 'Cold tires on a fun route');
      expect(cold).toBeDefined();
      expect(cold.overrides.telemetry.mode).toBe('values');
      expect(cold.overrides.telemetry.tire_temp_c).toBeLessThan(20);
      expect(cold.routingInputs.intent).toBe('fun');
    });

    it('includes "Rain on a fun route" with weather override and fun intent', () => {
      const presets = getBuiltInPresets();
      const rain = presets.find((p) => p.name === 'Rain on a fun route');
      expect(rain).toBeDefined();
      expect(rain.overrides.weather).toBeDefined();
      expect(rain.overrides.weather.category).toBeTruthy();
      expect(rain.routingInputs.intent).toBe('fun');
    });

    it('includes "Missing telemetry" with absent mode', () => {
      const presets = getBuiltInPresets();
      const missing = presets.find((p) => p.name === 'Missing telemetry');
      expect(missing).toBeDefined();
      expect(missing.overrides.telemetry.mode).toBe('absent');
    });

    it('includes "Non-fun route (overrides ignored by gating)" with non-sporty and non-fun intent', () => {
      const presets = getBuiltInPresets();
      const nonFun = presets.find((p) => p.name === 'Non-fun route (overrides ignored by gating)');
      expect(nonFun).toBeDefined();
      expect(nonFun.routingInputs.vehicleType).toBe('non-sporty');
      expect(nonFun.routingInputs.intent).not.toBe('fun');
    });
  });

  describe('assemblePreset (R5.1)', () => {
    it('captures current location override into the preset', () => {
      store.setLocation({ place: { lat: 48.13, lng: 11.58, name: 'Munich' }, simulated: true });
      const preset = assemblePreset('Test', store);
      expect(preset.overrides.location).toEqual({
        place: { lat: 48.13, lng: 11.58, name: 'Munich' },
        simulated: true,
      });
    });

    it('captures current weather override into the preset', () => {
      store.setWeather({ category: 'high', segment: { start: 0, end: 0.5 }, simulated: true });
      const preset = assemblePreset('Test', store);
      expect(preset.overrides.weather).toEqual({
        category: 'high',
        segment: { start: 0, end: 0.5 },
        simulated: true,
      });
    });

    it('captures current telemetry override into the preset', () => {
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 20, simulated: true });
      const preset = assemblePreset('Test', store);
      expect(preset.overrides.telemetry).toEqual({
        mode: 'values',
        engine_temp_c: 60,
        tire_temp_c: 20,
        simulated: true,
      });
    });

    it('includes routing inputs when provided', () => {
      const preset = assemblePreset('Test', store, { intent: 'fun', vehicleType: 'sporty' });
      expect(preset.routingInputs).toEqual({ intent: 'fun', vehicleType: 'sporty' });
    });

    it('omits routingInputs when not provided', () => {
      const preset = assemblePreset('Test', store);
      expect(preset.routingInputs).toBeUndefined();
    });

    it('creates an empty overrides object when no overrides are active', () => {
      const preset = assemblePreset('Empty', store);
      expect(preset.overrides).toEqual({});
      expect(preset.name).toBe('Empty');
    });
  });

  describe('applyPreset (R5.2)', () => {
    it('sets all overrides from the preset in one action', () => {
      const preset = {
        name: 'Full preset',
        overrides: {
          location: { place: { lat: 52.52, lng: 13.4 }, simulated: true },
          weather: { category: 'moderate', segment: { start: 0.2, end: 0.8 }, simulated: true },
          telemetry: { mode: 'values', engine_temp_c: 50, tire_temp_c: 15, simulated: true },
        },
      };

      applyPreset(preset, store);

      expect(store.active()).toEqual(['location', 'weather', 'telemetry']);
      expect(store.getLocation().place.lat).toBe(52.52);
      expect(store.getWeather().category).toBe('moderate');
      expect(store.getTelemetry().engine_temp_c).toBe(50);
    });

    it('clears previous overrides before applying', () => {
      store.setLocation({ place: { lat: 0, lng: 0 }, simulated: true });
      store.setWeather({ category: 'low', segment: { start: 0, end: 1 }, simulated: true });

      const preset = {
        name: 'Only telemetry',
        overrides: {
          telemetry: { mode: 'absent', simulated: true },
        },
      };

      applyPreset(preset, store);

      expect(store.active()).toEqual(['telemetry']);
      expect(store.getLocation()).toBeUndefined();
      expect(store.getWeather()).toBeUndefined();
    });

    it('badges are shown after applying (active overrides reflect preset)', () => {
      const preset = {
        name: 'Weather only',
        overrides: {
          weather: { category: 'severe', segment: { start: 0, end: 1 }, simulated: true },
        },
      };

      applyPreset(preset, store);

      // The store's active() drives badges — verify it reflects the preset
      expect(store.active()).toContain('weather');
      expect(store.active()).not.toContain('location');
      expect(store.active()).not.toContain('telemetry');
    });

    it('handles preset with empty overrides (clears all)', () => {
      store.setLocation({ place: { lat: 1, lng: 2 }, simulated: true });

      const preset = { name: 'Clear all', overrides: {} };
      applyPreset(preset, store);

      expect(store.active()).toEqual([]);
    });
  });

  describe('createScenarioPresets UI (R5.1, R5.2, R5.3, R5.4)', () => {
    it('renders built-in preset items', () => {
      const { el } = createScenarioPresets(container, store);
      const items = el.querySelectorAll('.scenario-presets__item');
      expect(items.length).toBe(4);
    });

    it('applies a built-in preset when Apply button is clicked', () => {
      createScenarioPresets(container, store);
      const applyBtns = container.querySelectorAll('.scenario-presets__apply-btn');

      // Click the first preset ("Cold tires on a fun route")
      applyBtns[0].click();

      expect(store.active()).toContain('telemetry');
      expect(store.getTelemetry().tire_temp_c).toBeLessThan(20);
    });

    it('calls onRoutingInputsChange when applying a preset with routing inputs', () => {
      const onRoutingInputsChange = vi.fn();
      createScenarioPresets(container, store, { onRoutingInputsChange });

      const applyBtns = container.querySelectorAll('.scenario-presets__apply-btn');
      // First preset has routingInputs: { intent: 'fun' }
      applyBtns[0].click();

      expect(onRoutingInputsChange).toHaveBeenCalledWith({ intent: 'fun' });
    });

    it('saves current overrides as a new preset (R5.1)', () => {
      const { el, getPresets } = createScenarioPresets(container, store);

      store.setLocation({ place: { lat: 40.7, lng: -74.0 }, simulated: true });

      const input = el.querySelector('.scenario-presets__save-input');
      const saveBtn = el.querySelector('.scenario-presets__save-btn');

      input.value = 'My NYC preset';
      saveBtn.click();

      const presets = getPresets();
      const custom = presets.find((p) => p.name === 'My NYC preset');
      expect(custom).toBeDefined();
      expect(custom.overrides.location.place.lat).toBe(40.7);
    });

    it('does not save a preset with an empty name', () => {
      const { el, getPresets } = createScenarioPresets(container, store);

      const saveBtn = el.querySelector('.scenario-presets__save-btn');
      saveBtn.click();

      // Only built-in presets should exist
      expect(getPresets()).toHaveLength(4);
    });

    it('shows user presets section after saving', () => {
      const { el } = createScenarioPresets(container, store);

      const userSection = el.querySelector('.scenario-presets__user-section');
      expect(userSection.hidden).toBe(true);

      const input = el.querySelector('.scenario-presets__save-input');
      const saveBtn = el.querySelector('.scenario-presets__save-btn');
      input.value = 'Custom';
      saveBtn.click();

      expect(userSection.hidden).toBe(false);
    });

    it('clears the input after saving', () => {
      const { el } = createScenarioPresets(container, store);

      const input = el.querySelector('.scenario-presets__save-input');
      const saveBtn = el.querySelector('.scenario-presets__save-btn');
      input.value = 'Custom';
      saveBtn.click();

      expect(input.value).toBe('');
    });

    it('addPreset programmatically adds a preset to the list', () => {
      const { getPresets, addPreset } = createScenarioPresets(container, store);

      addPreset({ name: 'External', overrides: {} });

      expect(getPresets()).toHaveLength(5);
      expect(getPresets().find((p) => p.name === 'External')).toBeDefined();
    });

    it('presets are in-memory only — no localStorage or sessionStorage usage (R5.4)', () => {
      // Spy on storage to ensure nothing is written
      const localSetItem = vi.spyOn(Storage.prototype, 'setItem');
      const sessionSetItem = vi.spyOn(Storage.prototype, 'setItem');

      createScenarioPresets(container, store);

      const applyBtns = container.querySelectorAll('.scenario-presets__apply-btn');
      applyBtns[0].click();

      const input = container.querySelector('.scenario-presets__save-input');
      const saveBtn = container.querySelector('.scenario-presets__save-btn');
      input.value = 'Test';
      saveBtn.click();

      expect(localSetItem).not.toHaveBeenCalled();
      expect(sessionSetItem).not.toHaveBeenCalled();

      localSetItem.mockRestore();
      sessionSetItem.mockRestore();
    });

    it('destroy removes the element from the DOM', () => {
      const { destroy } = createScenarioPresets(container, store);
      expect(container.querySelector('.scenario-presets')).not.toBeNull();

      destroy();
      expect(container.querySelector('.scenario-presets')).toBeNull();
    });
  });
});
