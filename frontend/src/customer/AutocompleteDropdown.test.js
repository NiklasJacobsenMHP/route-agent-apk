/**
 * Unit tests for AutocompleteDropdown.
 *
 * Covers the spec's correctness properties via concrete examples:
 *  - Char threshold gating + close below threshold (P1)
 *  - Rendering completeness: one item per suggestion, title + address (P2)
 *  - Selection populates input, closes, emits suggestion w/ coords (P3)
 *  - Error/empty resilience keeps input text, closes dropdown (P4)
 *  - Keyboard nav cycling + Enter select (P5)
 *  - ARIA roles + aria-activedescendant (P6)
 *  - Geographic bias inclusion (P11)
 *  - Max-results cap (P12)
 *  - Escape + outside click dismissal, debounce coalescing
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createAutocompleteDropdown } from './AutocompleteDropdown.js';

function makeSuggestions(n) {
  return Array.from({ length: n }, (_, i) => ({
    id: `id-${i}`,
    title: `Place ${i}`,
    address: `Locality ${i}`,
    position: { lat: 48 + i, lng: 11 + i },
  }));
}

function getDropdown() {
  return document.querySelector('.autocomplete-dropdown');
}

function getVisibleItems() {
  const dd = getDropdown();
  return dd && !dd.hidden ? [...dd.querySelectorAll('.autocomplete-dropdown__item')] : [];
}

async function typeAndFlush(input, value, ms = 300) {
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await vi.advanceTimersByTimeAsync(ms);
}

describe('AutocompleteDropdown', () => {
  let input;
  let instance;

  beforeEach(() => {
    vi.useFakeTimers();
    input = document.createElement('input');
    document.body.appendChild(input);
  });

  afterEach(() => {
    if (instance) instance.destroy();
    instance = null;
    input.remove();
    document.querySelectorAll('.autocomplete-dropdown').forEach((d) => d.remove());
    vi.useRealTimers();
  });

  it('does not query below the character threshold and closes any open dropdown', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(makeSuggestions(3));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    await typeAndFlush(input, 'Mu'); // 2 chars
    expect(fetchSuggestions).not.toHaveBeenCalled();
    expect(getVisibleItems()).toHaveLength(0);
  });

  it('queries at >= 3 chars and renders one item per suggestion with title + address', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(makeSuggestions(3));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    await typeAndFlush(input, 'Munich');

    expect(fetchSuggestions).toHaveBeenCalledTimes(1);
    const items = getVisibleItems();
    expect(items).toHaveLength(3);
    expect(items[0].querySelector('.autocomplete-dropdown__title').textContent).toBe('Place 0');
    expect(items[0].querySelector('.autocomplete-dropdown__address').textContent).toBe('Locality 0');
  });

  it('caps rendered suggestions at maxResults (default 5)', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(makeSuggestions(12));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    await typeAndFlush(input, 'Munich');
    expect(getVisibleItems()).toHaveLength(5);
  });

  it('passes the geographic bias to the fetch', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue([]);
    const bias = { lat: 52.5, lng: 13.4 };
    instance = createAutocompleteDropdown({
      input,
      onSelect: () => {},
      fetchSuggestions,
      getLocationBias: () => bias,
    });

    await typeAndFlush(input, 'Berlin');
    expect(fetchSuggestions).toHaveBeenCalledWith('Berlin', bias, expect.objectContaining({ signal: expect.anything() }));
  });

  it('selection populates the input, closes the dropdown, and emits the suggestion', async () => {
    const onSelect = vi.fn();
    const suggestions = makeSuggestions(3);
    const fetchSuggestions = vi.fn().mockResolvedValue(suggestions);
    instance = createAutocompleteDropdown({ input, onSelect, fetchSuggestions });

    await typeAndFlush(input, 'Munich');
    getVisibleItems()[1].click();

    expect(input.value).toBe('Place 1');
    expect(getVisibleItems()).toHaveLength(0);
    expect(onSelect).toHaveBeenCalledWith(suggestions[1]);
    expect(onSelect.mock.calls[0][0].position).toEqual({ lat: 49, lng: 12 });
  });

  it('closes silently and preserves input text on fetch error', async () => {
    const fetchSuggestions = vi.fn().mockRejectedValue(new Error('boom'));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    await typeAndFlush(input, 'Munich');
    expect(getVisibleItems()).toHaveLength(0);
    expect(input.value).toBe('Munich');
  });

  it('closes when the API returns no results', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue([]);
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    await typeAndFlush(input, 'Nowhere');
    expect(getDropdown() && !getDropdown().hidden).toBeFalsy();
  });

  it('coalesces rapid typing into a single debounced query', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(makeSuggestions(2));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });

    input.value = 'Mun';
    input.dispatchEvent(new Event('input'));
    await vi.advanceTimersByTimeAsync(100);
    input.value = 'Munich';
    input.dispatchEvent(new Event('input'));
    await vi.advanceTimersByTimeAsync(300);

    expect(fetchSuggestions).toHaveBeenCalledTimes(1);
    expect(fetchSuggestions).toHaveBeenCalledWith('Munich', null, expect.anything());
  });

  it('cycles highlight with ArrowDown/ArrowUp (wrapping) and selects on Enter', async () => {
    const onSelect = vi.fn();
    const suggestions = makeSuggestions(3);
    instance = createAutocompleteDropdown({ input, onSelect, fetchSuggestions: vi.fn().mockResolvedValue(suggestions) });

    await typeAndFlush(input, 'Munich');

    const down = () => input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }));
    const up = () => input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));

    down(); // 0
    expect(input.getAttribute('aria-activedescendant')).toBe(getVisibleItems()[0].id);
    down(); down(); // 1, 2
    expect(input.getAttribute('aria-activedescendant')).toBe(getVisibleItems()[2].id);
    down(); // wraps to 0
    expect(input.getAttribute('aria-activedescendant')).toBe(getVisibleItems()[0].id);
    up(); // wraps to 2
    expect(input.getAttribute('aria-activedescendant')).toBe(getVisibleItems()[2].id);

    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    expect(onSelect).toHaveBeenCalledWith(suggestions[2]);
    expect(input.value).toBe('Place 2');
  });

  it('exposes correct ARIA roles and combobox wiring', async () => {
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions: vi.fn().mockResolvedValue(makeSuggestions(2)) });

    expect(input.getAttribute('role')).toBe('combobox');
    expect(input.getAttribute('aria-expanded')).toBe('false');

    await typeAndFlush(input, 'Munich');

    const dd = getDropdown();
    expect(dd.getAttribute('role')).toBe('listbox');
    expect(input.getAttribute('aria-expanded')).toBe('true');
    expect(input.getAttribute('aria-controls')).toBe(dd.id);
    getVisibleItems().forEach((li) => expect(li.getAttribute('role')).toBe('option'));
  });

  it('closes on Escape without changing the input value', async () => {
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions: vi.fn().mockResolvedValue(makeSuggestions(2)) });
    await typeAndFlush(input, 'Munich');

    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    expect(getVisibleItems()).toHaveLength(0);
    expect(input.value).toBe('Munich');
  });

  it('closes on outside click', async () => {
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions: vi.fn().mockResolvedValue(makeSuggestions(2)) });
    await typeAndFlush(input, 'Munich');
    expect(getVisibleItems()).toHaveLength(2);

    document.body.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    expect(getVisibleItems()).toHaveLength(0);
  });

  it('drops below threshold after typing closes the dropdown and cancels pending', async () => {
    const fetchSuggestions = vi.fn().mockResolvedValue(makeSuggestions(2));
    instance = createAutocompleteDropdown({ input, onSelect: () => {}, fetchSuggestions });
    await typeAndFlush(input, 'Munich');
    expect(getVisibleItems()).toHaveLength(2);

    await typeAndFlush(input, 'Mu'); // back below threshold
    expect(getVisibleItems()).toHaveLength(0);
  });
});
