/**
 * WeatherOverride — Unit Tests
 * Validates: Requirements R2.1, R2.2, R2.3
 * Design: Components and Interfaces / Override editors
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';
import { createWeatherOverride } from './WeatherOverride.js';

describe('WeatherOverride', () => {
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

  describe('structure', () => {
    it('mounts into the provided container', () => {
      createWeatherOverride(container, store);

      expect(container.querySelector('.weather-override')).not.toBeNull();
    });

    it('renders a category select with risk categories', () => {
      createWeatherOverride(container, store);

      const select = container.querySelector('.weather-override__select');
      expect(select).not.toBeNull();

      const options = Array.from(select.querySelectorAll('option'));
      expect(options.map(o => o.value)).toEqual(['low', 'moderate', 'high', 'severe']);
    });

    it('renders segment start and end inputs', () => {
      createWeatherOverride(container, store);

      const inputs = container.querySelectorAll('.weather-override__input');
      expect(inputs.length).toBe(2);
      expect(inputs[0].getAttribute('aria-label')).toBe('Segment start (0–1)');
      expect(inputs[1].getAttribute('aria-label')).toBe('Segment end (0–1)');
    });

    it('renders apply and disable buttons', () => {
      createWeatherOverride(container, store);

      const applyBtn = container.querySelector('.weather-override__apply-btn');
      const clearBtn = container.querySelector('.weather-override__clear-btn');
      expect(applyBtn.textContent).toBe('Apply');
      expect(clearBtn.textContent).toBe('Disable');
    });
  });

  describe('injecting weather (R2.1)', () => {
    it('applies weather override with selected category and segment', () => {
      createWeatherOverride(container, store);

      const select = container.querySelector('.weather-override__select');
      const inputs = container.querySelectorAll('.weather-override__input');
      const applyBtn = container.querySelector('.weather-override__apply-btn');

      select.value = 'high';
      inputs[0].value = '0.2';
      inputs[1].value = '0.8';

      applyBtn.click();

      const weather = store.getWeather();
      expect(weather).toEqual({
        category: 'high',
        segment: { start: 0.2, end: 0.8 },
        simulated: true,
      });
    });

    it('uses default segment values (0 to 1) when not changed', () => {
      createWeatherOverride(container, store);

      const applyBtn = container.querySelector('.weather-override__apply-btn');
      applyBtn.click();

      const weather = store.getWeather();
      expect(weather.segment).toEqual({ start: 0, end: 1 });
    });

    it('defaults to "low" risk category', () => {
      createWeatherOverride(container, store);

      const applyBtn = container.querySelector('.weather-override__apply-btn');
      applyBtn.click();

      expect(store.getWeather().category).toBe('low');
    });
  });

  describe('badge while active (R2.2)', () => {
    it('badge is hidden when no weather override is active', () => {
      createWeatherOverride(container, store);

      const badge = container.querySelector('.weather-override__badge');
      expect(badge.hidden).toBe(true);
    });

    it('badge is shown when weather override is active', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'moderate', segment: { start: 0, end: 1 }, simulated: true });

      const badge = container.querySelector('.weather-override__badge');
      expect(badge.hidden).toBe(false);
    });

    it('badge shows "SIMULATED" text', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'severe', segment: { start: 0, end: 0.5 }, simulated: true });

      const badge = container.querySelector('.weather-override__badge');
      expect(badge.textContent).toBe('SIMULATED');
    });

    it('adds active class when override is set', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });

      const el = container.querySelector('.weather-override');
      expect(el.classList.contains('weather-override--active')).toBe(true);
    });

    it('removes active class when override is cleared', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'high', segment: { start: 0, end: 1 }, simulated: true });
      store.clearWeather();

      const el = container.querySelector('.weather-override');
      expect(el.classList.contains('weather-override--active')).toBe(false);
    });
  });

  describe('disabling reverts to real source (R2.3)', () => {
    it('disable button is disabled when no override is active', () => {
      createWeatherOverride(container, store);

      const clearBtn = container.querySelector('.weather-override__clear-btn');
      expect(clearBtn.disabled).toBe(true);
    });

    it('disable button is enabled when override is active', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'low', segment: { start: 0, end: 1 }, simulated: true });

      const clearBtn = container.querySelector('.weather-override__clear-btn');
      expect(clearBtn.disabled).toBe(false);
    });

    it('clicking disable clears the weather override from the store', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'moderate', segment: { start: 0.1, end: 0.9 }, simulated: true });

      const clearBtn = container.querySelector('.weather-override__clear-btn');
      clearBtn.click();

      expect(store.getWeather()).toBeUndefined();
    });

    it('clicking disable hides the badge', () => {
      createWeatherOverride(container, store);

      store.setWeather({ category: 'severe', segment: { start: 0, end: 1 }, simulated: true });

      const clearBtn = container.querySelector('.weather-override__clear-btn');
      clearBtn.click();

      const badge = container.querySelector('.weather-override__badge');
      expect(badge.hidden).toBe(true);
    });
  });

  describe('syncs with existing store state', () => {
    it('reflects active state when store already has weather override', () => {
      store.setWeather({ category: 'high', segment: { start: 0.3, end: 0.7 }, simulated: true });

      createWeatherOverride(container, store);

      const badge = container.querySelector('.weather-override__badge');
      expect(badge.hidden).toBe(false);

      const select = container.querySelector('.weather-override__select');
      expect(select.value).toBe('high');

      const inputs = container.querySelectorAll('.weather-override__input');
      expect(inputs[0].value).toBe('0.3');
      expect(inputs[1].value).toBe('0.7');
    });
  });

  describe('destroy', () => {
    it('removes the element from the DOM and unsubscribes', () => {
      const override = createWeatherOverride(container, store);

      override.destroy();

      expect(container.querySelector('.weather-override')).toBeNull();

      // After destroy, store changes should not throw
      store.setWeather({ category: 'low', segment: { start: 0, end: 1 }, simulated: true });
    });
  });
});
