/**
 * DebugShell — Unit Tests
 * Validates: Requirements R6.2, R6.4
 * Design: Architecture / DebugShell, Correctness Properties / Properties 2, 6
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';
import { createDebugShell } from './DebugShell.js';

describe('DebugShell', () => {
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

  describe('layout structure', () => {
    it('creates the shell with map, override, and inspector regions', () => {
      const shell = createDebugShell(container, store);

      expect(shell.mapRegion).toBeInstanceOf(HTMLElement);
      expect(shell.overrideRegion).toBeInstanceOf(HTMLElement);
      expect(shell.inspectorRegion).toBeInstanceOf(HTMLElement);
    });

    it('mounts into the provided container', () => {
      createDebugShell(container, store);

      const shellEl = container.querySelector('.debug-shell');
      expect(shellEl).not.toBeNull();
    });

    it('has accessible region labels', () => {
      const shell = createDebugShell(container, store);

      expect(shell.mapRegion.getAttribute('aria-label')).toBe('Map view');
      expect(shell.overrideRegion.getAttribute('aria-label')).toBe('Simulation overrides');
      expect(shell.inspectorRegion.getAttribute('aria-label')).toBe('Contract inspector');
    });
  });

  describe('global simulation banner (R6.2 — Property 2)', () => {
    it('banner is hidden when no overrides are active', () => {
      createDebugShell(container, store);

      const banner = container.querySelector('.debug-shell__banner');
      expect(banner.hidden).toBe(true);
    });

    it('banner is shown when any override is active', () => {
      createDebugShell(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      const banner = container.querySelector('.debug-shell__banner');
      expect(banner.hidden).toBe(false);
    });

    it('banner shows "SIMULATED INPUTS ACTIVE" text', () => {
      createDebugShell(container, store);

      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });

      const bannerText = container.querySelector('.debug-shell__banner-text');
      expect(bannerText.textContent).toBe('SIMULATED INPUTS ACTIVE');
    });

    it('banner appears for any single override type', () => {
      createDebugShell(container, store);
      const banner = container.querySelector('.debug-shell__banner');

      // Telemetry only
      store.setTelemetry({ mode: 'absent', simulated: true });
      expect(banner.hidden).toBe(false);
    });

    it('banner remains visible when multiple overrides are active', () => {
      createDebugShell(container, store);
      const banner = container.querySelector('.debug-shell__banner');

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });

      expect(banner.hidden).toBe(false);
    });

    it('banner hides when all overrides are cleared individually', () => {
      createDebugShell(container, store);
      const banner = container.querySelector('.debug-shell__banner');

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });

      store.clearLocation();
      expect(banner.hidden).toBe(false); // weather still active

      store.clearWeather();
      expect(banner.hidden).toBe(true); // all cleared
    });

    it('banner has role="alert" for accessibility', () => {
      createDebugShell(container, store);

      const banner = container.querySelector('.debug-shell__banner');
      expect(banner.getAttribute('role')).toBe('alert');
    });
  });

  describe('clear-all action (R6.4 — Property 6)', () => {
    it('provides a clear-all button in the banner', () => {
      createDebugShell(container, store);

      const clearBtn = container.querySelector('.debug-shell__clear-btn');
      expect(clearBtn).not.toBeNull();
      expect(clearBtn.textContent).toBe('Clear All');
    });

    it('clicking clear-all removes all overrides and hides the banner', () => {
      createDebugShell(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 25, simulated: true });

      const banner = container.querySelector('.debug-shell__banner');
      expect(banner.hidden).toBe(false);

      const clearBtn = container.querySelector('.debug-shell__clear-btn');
      clearBtn.click();

      expect(store.active()).toEqual([]);
      expect(banner.hidden).toBe(true);
    });
  });

  describe('destroy', () => {
    it('removes the shell from the DOM and unsubscribes', () => {
      const shell = createDebugShell(container, store);

      shell.destroy();

      expect(container.querySelector('.debug-shell')).toBeNull();

      // After destroy, store changes should not throw
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    });
  });
});
