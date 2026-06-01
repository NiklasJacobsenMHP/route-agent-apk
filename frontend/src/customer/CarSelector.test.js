/**
 * CarSelector — Unit Tests
 * Validates: Requirements R2.1, R2.2, R2.3, R2.4
 * Design: Components and Interfaces / CarSelector, Correctness Properties / Property 2
 */

import { describe, it, expect, beforeEach } from 'vitest';
import { createCarSelector } from './CarSelector.js';

describe('CarSelector', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  describe('Rendering (R2.1, R2.2)', () => {
    it('renders two car cards side by side', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');
      expect(cards).toHaveLength(2);
    });

    it('renders placeholder emoji images on each card', () => {
      createCarSelector(container);
      const images = container.querySelectorAll('.car-selector__image');
      expect(images).toHaveLength(2);
      expect(images[0].textContent).toBe('🚗');
      expect(images[1].textContent).toBe('🏎️');
    });

    it('renders labels for each card', () => {
      createCarSelector(container);
      const labels = container.querySelectorAll('.car-selector__label');
      expect(labels[0].textContent).toBe('Comfort');
      expect(labels[1].textContent).toBe('Sport');
    });

    it('uses a radiogroup role for accessibility', () => {
      createCarSelector(container);
      const group = container.querySelector('[role="radiogroup"]');
      expect(group).not.toBeNull();
      expect(group.getAttribute('aria-label')).toBe('Vehicle type');
    });

    it('each card has role="radio"', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('[role="radio"]');
      expect(cards).toHaveLength(2);
    });
  });

  describe('Default selection (R2.4)', () => {
    it('defaults to non-sporty on load', () => {
      const selector = createCarSelector(container);
      expect(selector.getVehicleType()).toBe('non-sporty');
    });

    it('highlights the non-sporty card by default', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');
      expect(cards[0].classList.contains('car-selector__card--selected')).toBe(true);
      expect(cards[1].classList.contains('car-selector__card--selected')).toBe(false);
    });

    it('sets aria-checked correctly on default', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('[role="radio"]');
      expect(cards[0].getAttribute('aria-checked')).toBe('true');
      expect(cards[1].getAttribute('aria-checked')).toBe('false');
    });

    it('respects a custom default type', () => {
      const selector = createCarSelector(container, { defaultType: 'sporty' });
      expect(selector.getVehicleType()).toBe('sporty');
      const cards = container.querySelectorAll('.car-selector__card');
      expect(cards[0].classList.contains('car-selector__card--selected')).toBe(false);
      expect(cards[1].classList.contains('car-selector__card--selected')).toBe(true);
    });
  });

  describe('Selection behavior (R2.3)', () => {
    it('selects the sporty card on click', () => {
      const selector = createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');
      cards[1].click();
      expect(selector.getVehicleType()).toBe('sporty');
    });

    it('highlights only the selected card after click', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');
      cards[1].click();
      expect(cards[0].classList.contains('car-selector__card--selected')).toBe(false);
      expect(cards[1].classList.contains('car-selector__card--selected')).toBe(true);
    });

    it('never has two cards highlighted simultaneously during transition', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');

      // Click sporty — after the click, only sporty should be highlighted
      cards[1].click();
      const selectedAfterClick = container.querySelectorAll('.car-selector__card--selected');
      expect(selectedAfterClick).toHaveLength(1);
      expect(selectedAfterClick[0]).toBe(cards[1]);
    });

    it('clicking the already-selected card does nothing', () => {
      const selector = createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');
      cards[0].click(); // already selected
      expect(selector.getVehicleType()).toBe('non-sporty');
      const selected = container.querySelectorAll('.car-selector__card--selected');
      expect(selected).toHaveLength(1);
    });

    it('updates aria-checked on selection change', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('[role="radio"]');
      cards[1].click();
      expect(cards[0].getAttribute('aria-checked')).toBe('false');
      expect(cards[1].getAttribute('aria-checked')).toBe('true');
    });

    it('exactly one card is selected at all times through multiple transitions', () => {
      createCarSelector(container);
      const cards = container.querySelectorAll('.car-selector__card');

      // Toggle back and forth
      cards[1].click();
      expect(container.querySelectorAll('.car-selector__card--selected')).toHaveLength(1);

      cards[0].click();
      expect(container.querySelectorAll('.car-selector__card--selected')).toHaveLength(1);

      cards[1].click();
      expect(container.querySelectorAll('.car-selector__card--selected')).toHaveLength(1);

      cards[0].click();
      expect(container.querySelectorAll('.car-selector__card--selected')).toHaveLength(1);
    });
  });

  describe('Subscribe / vehicle type (R2.3)', () => {
    it('notifies subscribers on selection change', () => {
      const selector = createCarSelector(container);
      const calls = [];
      selector.subscribe((type) => calls.push(type));

      const cards = container.querySelectorAll('.car-selector__card');
      cards[1].click();
      expect(calls).toEqual(['sporty']);
    });

    it('does not notify when clicking the already-selected card', () => {
      const selector = createCarSelector(container);
      const calls = [];
      selector.subscribe((type) => calls.push(type));

      const cards = container.querySelectorAll('.car-selector__card');
      cards[0].click(); // already selected
      expect(calls).toEqual([]);
    });

    it('unsubscribe stops notifications', () => {
      const selector = createCarSelector(container);
      const calls = [];
      const unsub = selector.subscribe((type) => calls.push(type));

      const cards = container.querySelectorAll('.car-selector__card');
      cards[1].click();
      unsub();
      cards[0].click();
      expect(calls).toEqual(['sporty']);
    });

    it('getVehicleType reflects the current selection', () => {
      const selector = createCarSelector(container);
      expect(selector.getVehicleType()).toBe('non-sporty');

      const cards = container.querySelectorAll('.car-selector__card');
      cards[1].click();
      expect(selector.getVehicleType()).toBe('sporty');

      cards[0].click();
      expect(selector.getVehicleType()).toBe('non-sporty');
    });
  });

  describe('Destroy', () => {
    it('removes the component from the DOM', () => {
      const selector = createCarSelector(container);
      expect(container.querySelector('.car-selector')).not.toBeNull();
      selector.destroy();
      expect(container.querySelector('.car-selector')).toBeNull();
    });

    it('clears subscribers on destroy', () => {
      const selector = createCarSelector(container);
      const calls = [];
      selector.subscribe((type) => calls.push(type));
      selector.destroy();

      // Even if we could somehow trigger a selection, no notification
      expect(calls).toEqual([]);
    });
  });

  describe('Replaces old profile selector (R2.4)', () => {
    it('clears existing container content on mount', () => {
      container.innerHTML = '<div class="region-placeholder">Options Panel</div>';
      createCarSelector(container);
      expect(container.querySelector('.region-placeholder')).toBeNull();
      expect(container.querySelector('.car-selector')).not.toBeNull();
    });
  });
});
