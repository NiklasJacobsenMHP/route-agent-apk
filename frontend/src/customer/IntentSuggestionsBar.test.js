/**
 * Unit tests for IntentSuggestionsBar.
 *
 * Covers:
 *  - Renders the four supported intents (P7 — content)
 *  - show()/hide() visibility toggling (P7)
 *  - Chip click invokes onIntentSelect with the intent keyword (P8)
 *  - Loading disables all chips + marks the selected one; clears on resolve (P9)
 *  - Failure still re-enables chips (R2.6)
 *  - Concurrent clicks are ignored while a request is pending (R2.4)
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createIntentSuggestionsBar } from './IntentSuggestionsBar.js';

describe('IntentSuggestionsBar', () => {
  let container;
  let instance;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    if (instance) instance.destroy();
    instance = null;
    container.remove();
  });

  function chips() {
    return [...container.querySelectorAll('.intent-suggestions__chip')];
  }

  it('renders chips for scenic, fun, blend, and comfort', () => {
    instance = createIntentSuggestionsBar({ container, onIntentSelect: () => {} });
    const intents = chips().map((c) => c.dataset.intent);
    expect(intents).toEqual(['scenic', 'fun', 'blend', 'comfort']);
  });

  it('uses a friendly "Make it" label and shows "Balanced" for the blend keyword', () => {
    const onIntentSelect = vi.fn().mockResolvedValue(undefined);
    instance = createIntentSuggestionsBar({ container, onIntentSelect });
    instance.show();

    expect(container.querySelector('.intent-suggestions__label').textContent).toBe('Make it');

    const blendChip = chips().find((c) => c.dataset.intent === 'blend');
    expect(blendChip.textContent).toContain('Balanced');

    // The keyword sent to the backend is still 'blend', not the display label.
    blendChip.click();
    expect(onIntentSelect).toHaveBeenCalledWith('blend');
  });

  it('is hidden by default and toggles with show()/hide()', () => {
    instance = createIntentSuggestionsBar({ container, onIntentSelect: () => {} });
    expect(instance.isVisible()).toBe(false);
    instance.show();
    expect(instance.isVisible()).toBe(true);
    instance.hide();
    expect(instance.isVisible()).toBe(false);
  });

  it('invokes onIntentSelect with the selected intent keyword', async () => {
    const onIntentSelect = vi.fn().mockResolvedValue(undefined);
    instance = createIntentSuggestionsBar({ container, onIntentSelect });
    instance.show();

    chips().find((c) => c.dataset.intent === 'scenic').click();
    expect(onIntentSelect).toHaveBeenCalledWith('scenic');
  });

  it('disables all chips and marks the selected one while a request is pending', async () => {
    let resolve;
    const onIntentSelect = vi.fn(() => new Promise((r) => { resolve = r; }));
    instance = createIntentSuggestionsBar({ container, onIntentSelect });
    instance.show();

    chips().find((c) => c.dataset.intent === 'fun').click();

    // Pending: all disabled, fun is loading
    expect(chips().every((c) => c.disabled)).toBe(true);
    const fun = chips().find((c) => c.dataset.intent === 'fun');
    expect(fun.classList.contains('intent-suggestions__chip--loading')).toBe(true);
    expect(fun.getAttribute('aria-busy')).toBe('true');

    resolve();
    await Promise.resolve();
    await Promise.resolve();

    // Resolved: all re-enabled, no loading
    expect(chips().every((c) => !c.disabled)).toBe(true);
    expect(chips().some((c) => c.classList.contains('intent-suggestions__chip--loading'))).toBe(false);
  });

  it('re-enables chips even when the request fails', async () => {
    const onIntentSelect = vi.fn().mockRejectedValue(new Error('reshaping failed'));
    instance = createIntentSuggestionsBar({ container, onIntentSelect });
    instance.show();

    chips().find((c) => c.dataset.intent === 'comfort').click();
    await Promise.resolve();
    await Promise.resolve();

    expect(chips().every((c) => !c.disabled)).toBe(true);
  });

  it('ignores additional clicks while a request is already pending', async () => {
    let resolve;
    const onIntentSelect = vi.fn(() => new Promise((r) => { resolve = r; }));
    instance = createIntentSuggestionsBar({ container, onIntentSelect });
    instance.show();

    chips().find((c) => c.dataset.intent === 'scenic').click();
    chips().find((c) => c.dataset.intent === 'blend').click(); // should be ignored

    expect(onIntentSelect).toHaveBeenCalledTimes(1);
    expect(onIntentSelect).toHaveBeenCalledWith('scenic');

    resolve();
    await Promise.resolve();
  });

  it('setLoading/clearLoading are usable directly', () => {
    instance = createIntentSuggestionsBar({ container, onIntentSelect: () => {} });
    instance.setLoading('blend');
    expect(chips().every((c) => c.disabled)).toBe(true);
    expect(chips().find((c) => c.dataset.intent === 'blend').classList.contains('intent-suggestions__chip--loading')).toBe(true);
    instance.clearLoading();
    expect(chips().every((c) => !c.disabled)).toBe(true);
  });
});
