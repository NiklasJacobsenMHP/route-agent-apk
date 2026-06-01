/**
 * TelemetryOverride — Unit Tests
 * Validates: Requirements R3.1, R3.2, R3.3, R3.4
 * Design: Components and Interfaces / Override editors, Correctness Properties / Property 5
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';
import { createTelemetryOverride } from './TelemetryOverride.js';

describe('TelemetryOverride', () => {
  let container;
  let store;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    store = createOverrideStore();
  });

  afterEach(() => {
    container.remove();
  });

  describe('structure and mounting', () => {
    it('mounts into the provided container', () => {
      createTelemetryOverride(container, store);
      expect(container.querySelector('.telemetry-override')).not.toBeNull();
    });

    it('renders a title', () => {
      createTelemetryOverride(container, store);
      const title = container.querySelector('.telemetry-override__title');
      expect(title.textContent).toBe('Vehicle Telemetry');
    });

    it('renders three mode radio buttons', () => {
      createTelemetryOverride(container, store);
      const radios = container.querySelectorAll('input[name="telemetry-mode"]');
      expect(radios.length).toBe(3);
    });

    it('defaults to "real" mode', () => {
      createTelemetryOverride(container, store);
      const realRadio = container.querySelector('input[value="real"]');
      expect(realRadio.checked).toBe(true);
    });
  });

  describe('badge display (R3.3)', () => {
    it('badge is hidden when no telemetry override is active', () => {
      createTelemetryOverride(container, store);
      const badge = container.querySelector('.telemetry-override__badge');
      expect(badge.hidden).toBe(true);
    });

    it('badge is shown when "values" mode is applied', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

      const badge = container.querySelector('.telemetry-override__badge');
      expect(badge.hidden).toBe(false);
      expect(badge.textContent).toBe('SIMULATED');
    });

    it('badge is shown when "absent" mode is active', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'absent', simulated: true });

      const badge = container.querySelector('.telemetry-override__badge');
      expect(badge.hidden).toBe(false);
    });

    it('badge is hidden after clearing the override', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });
      store.clearTelemetry();

      const badge = container.querySelector('.telemetry-override__badge');
      expect(badge.hidden).toBe(true);
    });
  });

  describe('simulated values mode (R3.1)', () => {
    it('shows values panel when "values" radio is selected', () => {
      createTelemetryOverride(container, store);

      const valuesRadio = container.querySelector('input[value="values"]');
      valuesRadio.checked = true;
      valuesRadio.dispatchEvent(new Event('change', { bubbles: true }));

      const panel = container.querySelector('.telemetry-override__values-panel');
      expect(panel.hidden).toBe(false);
    });

    it('hides values panel when "real" radio is selected', () => {
      createTelemetryOverride(container, store);

      // Switch to values first
      const valuesRadio = container.querySelector('input[value="values"]');
      valuesRadio.checked = true;
      valuesRadio.dispatchEvent(new Event('change', { bubbles: true }));

      // Switch back to real
      const realRadio = container.querySelector('input[value="real"]');
      realRadio.checked = true;
      realRadio.dispatchEvent(new Event('change', { bubbles: true }));

      const panel = container.querySelector('.telemetry-override__values-panel');
      expect(panel.hidden).toBe(true);
    });

    it('applies engine and tire temps to the store on Apply click', () => {
      createTelemetryOverride(container, store);

      // Select values mode
      const valuesRadio = container.querySelector('input[value="values"]');
      valuesRadio.checked = true;
      valuesRadio.dispatchEvent(new Event('change', { bubbles: true }));

      // Set values
      const engineInput = container.querySelector('#telemetry-engine_temp_c');
      const tireInput = container.querySelector('#telemetry-tire_temp_c');
      engineInput.value = '95';
      tireInput.value = '40';

      // Click apply
      const applyBtn = container.querySelector('.telemetry-override__apply-btn');
      applyBtn.click();

      const telemetry = store.getTelemetry();
      expect(telemetry).toEqual({
        mode: 'values',
        engine_temp_c: 95,
        tire_temp_c: 40,
        simulated: true,
      });
    });

    it('includes ambient_temp_c when provided', () => {
      createTelemetryOverride(container, store);

      const valuesRadio = container.querySelector('input[value="values"]');
      valuesRadio.checked = true;
      valuesRadio.dispatchEvent(new Event('change', { bubbles: true }));

      const engineInput = container.querySelector('#telemetry-engine_temp_c');
      const tireInput = container.querySelector('#telemetry-tire_temp_c');
      const ambientInput = container.querySelector('#telemetry-ambient_temp_c');
      engineInput.value = '90';
      tireInput.value = '35';
      ambientInput.value = '15';

      const applyBtn = container.querySelector('.telemetry-override__apply-btn');
      applyBtn.click();

      const telemetry = store.getTelemetry();
      expect(telemetry).toEqual({
        mode: 'values',
        engine_temp_c: 90,
        tire_temp_c: 35,
        ambient_temp_c: 15,
        simulated: true,
      });
    });

    it('does not apply when required fields are empty', () => {
      createTelemetryOverride(container, store);

      const valuesRadio = container.querySelector('input[value="values"]');
      valuesRadio.checked = true;
      valuesRadio.dispatchEvent(new Event('change', { bubbles: true }));

      // Clear required fields
      const engineInput = container.querySelector('#telemetry-engine_temp_c');
      const tireInput = container.querySelector('#telemetry-tire_temp_c');
      engineInput.value = '';
      tireInput.value = '';

      const applyBtn = container.querySelector('.telemetry-override__apply-btn');
      applyBtn.click();

      expect(store.getTelemetry()).toBeUndefined();
    });
  });

  describe('absent mode — thermal_checked=false path (R3.2, Property 5)', () => {
    it('selecting "absent" immediately sets the store to absent mode', () => {
      createTelemetryOverride(container, store);

      const absentRadio = container.querySelector('input[value="absent"]');
      absentRadio.checked = true;
      absentRadio.dispatchEvent(new Event('change', { bubbles: true }));

      const telemetry = store.getTelemetry();
      expect(telemetry).toEqual({ mode: 'absent', simulated: true });
    });

    it('absent mode hides the values panel', () => {
      createTelemetryOverride(container, store);

      const absentRadio = container.querySelector('input[value="absent"]');
      absentRadio.checked = true;
      absentRadio.dispatchEvent(new Event('change', { bubbles: true }));

      const panel = container.querySelector('.telemetry-override__values-panel');
      expect(panel.hidden).toBe(true);
    });
  });

  describe('clearing override (R3.4)', () => {
    it('selecting "real" mode clears the telemetry override from the store', () => {
      createTelemetryOverride(container, store);

      // Set an override first
      store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

      // Switch to real
      const realRadio = container.querySelector('input[value="real"]');
      realRadio.checked = true;
      realRadio.dispatchEvent(new Event('change', { bubbles: true }));

      expect(store.getTelemetry()).toBeUndefined();
    });

    it('clicking "Clear Override" button clears the store and resets to real mode', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'absent', simulated: true });

      const clearBtn = container.querySelector('.telemetry-override__clear-btn');
      clearBtn.click();

      expect(store.getTelemetry()).toBeUndefined();
      const realRadio = container.querySelector('input[value="real"]');
      expect(realRadio.checked).toBe(true);
    });

    it('clear button is hidden when no override is active', () => {
      createTelemetryOverride(container, store);
      const clearBtn = container.querySelector('.telemetry-override__clear-btn');
      expect(clearBtn.hidden).toBe(true);
    });

    it('clear button is shown when an override is active', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'absent', simulated: true });

      const clearBtn = container.querySelector('.telemetry-override__clear-btn');
      expect(clearBtn.hidden).toBe(false);
    });
  });

  describe('external store changes (e.g. clearAll)', () => {
    it('resets UI when store is cleared externally', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'values', engine_temp_c: 80, tire_temp_c: 30, simulated: true });

      // Simulate external clear (e.g. from DebugShell clearAll)
      store.clearAll();

      const badge = container.querySelector('.telemetry-override__badge');
      expect(badge.hidden).toBe(true);

      const realRadio = container.querySelector('input[value="real"]');
      expect(realRadio.checked).toBe(true);

      const panel = container.querySelector('.telemetry-override__values-panel');
      expect(panel.hidden).toBe(true);
    });

    it('syncs UI when store is set externally to values mode', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'values', engine_temp_c: 100, tire_temp_c: 50, ambient_temp_c: 22, simulated: true });

      const valuesRadio = container.querySelector('input[value="values"]');
      expect(valuesRadio.checked).toBe(true);

      const engineInput = container.querySelector('#telemetry-engine_temp_c');
      expect(engineInput.value).toBe('100');

      const tireInput = container.querySelector('#telemetry-tire_temp_c');
      expect(tireInput.value).toBe('50');

      const ambientInput = container.querySelector('#telemetry-ambient_temp_c');
      expect(ambientInput.value).toBe('22');
    });

    it('syncs UI when store is set externally to absent mode', () => {
      createTelemetryOverride(container, store);

      store.setTelemetry({ mode: 'absent', simulated: true });

      const absentRadio = container.querySelector('input[value="absent"]');
      expect(absentRadio.checked).toBe(true);
    });
  });

  describe('destroy', () => {
    it('removes the element from the DOM', () => {
      const instance = createTelemetryOverride(container, store);
      instance.destroy();
      expect(container.querySelector('.telemetry-override')).toBeNull();
    });

    it('unsubscribes from the store', () => {
      const instance = createTelemetryOverride(container, store);
      instance.destroy();

      // Should not throw after destroy
      store.setTelemetry({ mode: 'absent', simulated: true });
    });
  });
});
