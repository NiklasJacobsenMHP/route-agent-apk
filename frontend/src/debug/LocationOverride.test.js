/**
 * LocationOverride — Unit Tests
 * Validates: Requirements R1.1, R1.2, R1.3
 * Design: Components and Interfaces / Override editors
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { createOverrideStore } from './OverrideStore.js';
import { createLocationOverride } from './LocationOverride.js';

describe('LocationOverride', () => {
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

  describe('component structure', () => {
    it('creates the component and mounts into the container', () => {
      createLocationOverride(container, store);

      const el = container.querySelector('.location-override');
      expect(el).not.toBeNull();
    });

    it('has a title', () => {
      createLocationOverride(container, store);

      const title = container.querySelector('.location-override__title');
      expect(title.textContent).toBe('Location Override');
    });

    it('has latitude, longitude, and place name inputs', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const nameInput = container.querySelector('#location-override-name');

      expect(latInput).not.toBeNull();
      expect(latInput.type).toBe('number');
      expect(lngInput).not.toBeNull();
      expect(lngInput.type).toBe('number');
      expect(nameInput).not.toBeNull();
      expect(nameInput.type).toBe('text');
    });

    it('has set and clear buttons', () => {
      createLocationOverride(container, store);

      const setBtn = container.querySelector('.location-override__set-btn');
      const clearBtn = container.querySelector('.location-override__clear-btn');

      expect(setBtn).not.toBeNull();
      expect(setBtn.textContent).toBe('Set Location');
      expect(clearBtn).not.toBeNull();
      expect(clearBtn.textContent).toBe('Clear');
    });

    it('has accessible form label', () => {
      createLocationOverride(container, store);

      const form = container.querySelector('.location-override__form');
      expect(form.getAttribute('aria-label')).toBe('Set simulated location');
    });
  });

  describe('setting a simulated location (R1.1)', () => {
    it('sets location in the store when form is submitted with valid coordinates', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const form = container.querySelector('.location-override__form');

      latInput.value = '48.1351';
      lngInput.value = '11.582';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      const loc = store.getLocation();
      expect(loc).toEqual({
        place: { lat: 48.1351, lng: 11.582 },
        simulated: true,
      });
    });

    it('includes place name when provided', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const nameInput = container.querySelector('#location-override-name');
      const form = container.querySelector('.location-override__form');

      latInput.value = '48.1351';
      lngInput.value = '11.582';
      nameInput.value = 'Munich';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      const loc = store.getLocation();
      expect(loc.place.name).toBe('Munich');
    });

    it('does not set location when latitude is empty', () => {
      createLocationOverride(container, store);

      const lngInput = container.querySelector('#location-override-lng');
      const form = container.querySelector('.location-override__form');

      lngInput.value = '11.582';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      expect(store.getLocation()).toBeUndefined();
    });

    it('does not set location when longitude is empty', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const form = container.querySelector('.location-override__form');

      latInput.value = '48.1351';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      expect(store.getLocation()).toBeUndefined();
    });

    it('rejects latitude out of range', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const form = container.querySelector('.location-override__form');

      latInput.value = '91';
      lngInput.value = '11.582';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      expect(store.getLocation()).toBeUndefined();
    });

    it('rejects longitude out of range', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const form = container.querySelector('.location-override__form');

      latInput.value = '48.1351';
      lngInput.value = '181';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      expect(store.getLocation()).toBeUndefined();
    });

    it('accepts boundary values (-90, 90 lat; -180, 180 lng)', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const form = container.querySelector('.location-override__form');

      latInput.value = '-90';
      lngInput.value = '180';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      const loc = store.getLocation();
      expect(loc.place.lat).toBe(-90);
      expect(loc.place.lng).toBe(180);
    });
  });

  describe('badge while active (R1.2)', () => {
    it('badge is hidden when no location override is active', () => {
      createLocationOverride(container, store);

      const badge = container.querySelector('.location-override__badge');
      expect(badge.hidden).toBe(true);
    });

    it('badge is shown when location override is active', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      const badge = container.querySelector('.location-override__badge');
      expect(badge.hidden).toBe(false);
    });

    it('badge shows "SIMULATED" text', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      const badge = container.querySelector('.location-override__badge');
      expect(badge.textContent).toBe('SIMULATED');
    });

    it('badge hides when location override is cleared', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
      store.clearLocation();

      const badge = container.querySelector('.location-override__badge');
      expect(badge.hidden).toBe(true);
    });

    it('badge has accessible label', () => {
      createLocationOverride(container, store);

      const badge = container.querySelector('.location-override__badge');
      expect(badge.getAttribute('aria-label')).toBe('Location is simulated');
    });
  });

  describe('clearing reverts to real location (R1.3)', () => {
    it('clear button is disabled when no override is active', () => {
      createLocationOverride(container, store);

      const clearBtn = container.querySelector('.location-override__clear-btn');
      expect(clearBtn.disabled).toBe(true);
    });

    it('clear button is enabled when override is active', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      const clearBtn = container.querySelector('.location-override__clear-btn');
      expect(clearBtn.disabled).toBe(false);
    });

    it('clicking clear removes the location override from the store', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });

      const clearBtn = container.querySelector('.location-override__clear-btn');
      clearBtn.click();

      expect(store.getLocation()).toBeUndefined();
      expect(store.active()).not.toContain('location');
    });

    it('clicking clear resets the input fields', () => {
      createLocationOverride(container, store);

      const latInput = container.querySelector('#location-override-lat');
      const lngInput = container.querySelector('#location-override-lng');
      const nameInput = container.querySelector('#location-override-name');
      const form = container.querySelector('.location-override__form');

      latInput.value = '48.1351';
      lngInput.value = '11.582';
      nameInput.value = 'Munich';
      form.dispatchEvent(new Event('submit', { cancelable: true }));

      const clearBtn = container.querySelector('.location-override__clear-btn');
      clearBtn.click();

      expect(latInput.value).toBe('');
      expect(lngInput.value).toBe('');
      expect(nameInput.value).toBe('');
    });
  });

  describe('status display', () => {
    it('shows active location details when override is set', () => {
      createLocationOverride(container, store);

      store.setLocation({ place: { lat: 48.13, lng: 11.58, name: 'Munich' }, simulated: true });

      const status = container.querySelector('.location-override__status');
      expect(status.hidden).toBe(false);
      expect(status.textContent).toContain('48.13');
      expect(status.textContent).toContain('11.58');
      expect(status.textContent).toContain('Munich');
    });

    it('hides status when no override is active', () => {
      createLocationOverride(container, store);

      const status = container.querySelector('.location-override__status');
      expect(status.hidden).toBe(true);
    });

    it('status has aria-live for accessibility', () => {
      createLocationOverride(container, store);

      const status = container.querySelector('.location-override__status');
      expect(status.getAttribute('aria-live')).toBe('polite');
    });
  });

  describe('destroy', () => {
    it('removes the component from the DOM', () => {
      const instance = createLocationOverride(container, store);

      instance.destroy();

      expect(container.querySelector('.location-override')).toBeNull();
    });

    it('unsubscribes from store changes', () => {
      const instance = createLocationOverride(container, store);

      instance.destroy();

      // After destroy, store changes should not throw
      store.setLocation({ place: { lat: 48.13, lng: 11.58 }, simulated: true });
    });
  });
});
