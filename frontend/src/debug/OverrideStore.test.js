/**
 * OverrideStore — Unit Tests
 * Validates: Requirements R6.2, R6.4
 * Design: Data Models / OverrideStore, Correctness Properties / Properties 2, 6
 */

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';

describe('OverrideStore', () => {
  let store;

  beforeEach(() => {
    store = createOverrideStore();
  });

  describe('active()', () => {
    it('returns empty array when no overrides are set', () => {
      expect(store.active()).toEqual([]);
    });

    it('includes "location" when location override is set', () => {
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      expect(store.active()).toContain('location');
    });

    it('includes "weather" when weather override is set', () => {
      store.setWeather({ category: 'rain', segment: { start: 0, end: 0.5 }, simulated: true });
      expect(store.active()).toContain('weather');
    });

    it('includes "telemetry" when telemetry override is set (values mode)', () => {
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 25, simulated: true });
      expect(store.active()).toContain('telemetry');
    });

    it('includes "telemetry" when telemetry override is set (absent mode)', () => {
      store.setTelemetry({ mode: 'absent', simulated: true });
      expect(store.active()).toContain('telemetry');
    });

    it('returns all three when all overrides are set', () => {
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 25, simulated: true });
      expect(store.active()).toEqual(['location', 'weather', 'telemetry']);
    });
  });

  describe('setLocation / getLocation / clearLocation', () => {
    it('stores and retrieves a location override', () => {
      const loc = { place: { lat: 48.13, lng: 11.58, name: 'Munich' }, simulated: true };
      store.setLocation(loc);
      expect(store.getLocation()).toEqual(loc);
    });

    it('always sets simulated: true regardless of input', () => {
      store.setLocation({ place: { lat: 0, lng: 0 } });
      expect(store.getLocation().simulated).toBe(true);
    });

    it('clearLocation removes the override', () => {
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.clearLocation();
      expect(store.getLocation()).toBeUndefined();
      expect(store.active()).not.toContain('location');
    });
  });

  describe('setWeather / getWeather / clearWeather', () => {
    it('stores and retrieves a weather override', () => {
      const weather = { category: 'heavy_rain', segment: { start: 0.2, end: 0.8 }, simulated: true };
      store.setWeather(weather);
      expect(store.getWeather()).toEqual(weather);
    });

    it('clearWeather removes the override', () => {
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      store.clearWeather();
      expect(store.getWeather()).toBeUndefined();
      expect(store.active()).not.toContain('weather');
    });
  });

  describe('setTelemetry / getTelemetry / clearTelemetry', () => {
    it('stores values mode telemetry', () => {
      const tel = { mode: 'values', engine_temp_c: 80, tire_temp_c: 35, ambient_temp_c: 20, simulated: true };
      store.setTelemetry(tel);
      expect(store.getTelemetry()).toEqual(tel);
    });

    it('stores absent mode telemetry', () => {
      const tel = { mode: 'absent', simulated: true };
      store.setTelemetry(tel);
      expect(store.getTelemetry()).toEqual(tel);
    });

    it('clearTelemetry removes the override', () => {
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 25, simulated: true });
      store.clearTelemetry();
      expect(store.getTelemetry()).toBeUndefined();
      expect(store.active()).not.toContain('telemetry');
    });
  });

  describe('clearAll (R6.4 — one-shot clear)', () => {
    it('clears all overrides at once', () => {
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      store.setTelemetry({ mode: 'values', engine_temp_c: 60, tire_temp_c: 25, simulated: true });

      store.clearAll();

      expect(store.active()).toEqual([]);
      expect(store.getLocation()).toBeUndefined();
      expect(store.getWeather()).toBeUndefined();
      expect(store.getTelemetry()).toBeUndefined();
    });

    it('notifies listeners only once on clearAll', () => {
      const listener = vi.fn();
      store.subscribe(listener);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      listener.mockClear();

      store.clearAll();

      // clearAll should trigger exactly one notification
      expect(listener).toHaveBeenCalledTimes(1);
      expect(listener).toHaveBeenCalledWith([]);
    });
  });

  describe('subscribe', () => {
    it('notifies listeners when overrides change', () => {
      const listener = vi.fn();
      store.subscribe(listener);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      expect(listener).toHaveBeenCalledWith(['location']);

      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      expect(listener).toHaveBeenCalledWith(['location', 'weather']);
    });

    it('returns an unsubscribe function', () => {
      const listener = vi.fn();
      const unsubscribe = store.subscribe(listener);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      expect(listener).toHaveBeenCalledTimes(1);

      unsubscribe();

      store.setWeather({ category: 'rain', segment: { start: 0, end: 1 }, simulated: true });
      expect(listener).toHaveBeenCalledTimes(1); // no additional call
    });

    it('notifies on clear operations', () => {
      const listener = vi.fn();
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      store.subscribe(listener);
      store.clearLocation();

      expect(listener).toHaveBeenCalledWith([]);
    });
  });
});
