/**
 * AutocompleteDropdown — place suggestions for a Location_Input.
 *
 * Attaches to a text input, debounces typing, queries place suggestions (via the
 * backend autosuggest proxy by default — the HERE key never reaches the browser),
 * and renders a positioned dropdown with keyboard navigation and ARIA support.
 *
 * Deviation from design.md: the design passed an `apiKey` and called HERE directly.
 * Per the chosen backend-proxy approach, this component instead takes an injectable
 * `fetchSuggestions(query, bias, { signal })` callable (default: the proxy client),
 * keeping the key server-side and making the component trivially testable.
 *
 * Requirements: R1.1–R1.10, R4.2, R4.3, R4.4
 */

import { fetchPlaceSuggestions } from './autosuggest.js';
import './autocomplete-dropdown.css';

let _dropdownSeq = 0;

/**
 * @typedef {Object} PlaceSuggestion
 * @property {string} id
 * @property {string} title
 * @property {string} address
 * @property {{lat: number, lng: number}} position
 */

/**
 * @typedef {Object} AutocompleteOptions
 * @property {HTMLInputElement} input - The Location_Input to attach to
 * @property {() => ({lat: number, lng: number} | null)} [getLocationBias] - Map center / driver location
 * @property {(suggestion: PlaceSuggestion) => void} onSelect - Called when a suggestion is chosen
 * @property {(query: string, bias: object|null, opts: {signal: AbortSignal}) => Promise<PlaceSuggestion[]>} [fetchSuggestions]
 * @property {number} [debounceMs=300]
 * @property {number} [maxResults=5]
 * @property {number} [minChars=3]
 *
 * @typedef {Object} AutocompleteInstance
 * @property {() => void} close
 * @property {() => void} destroy
 */

/**
 * Creates an AutocompleteDropdown attached to the given input.
 * @param {AutocompleteOptions} options
 * @returns {AutocompleteInstance}
 */
export function createAutocompleteDropdown(options) {
  const {
    input,
    getLocationBias = () => null,
    onSelect,
    fetchSuggestions = (q, bias, opts) =>
      fetchPlaceSuggestions(q, bias, { ...opts, limit: maxResults }),
    debounceMs = 300,
    maxResults = 5,
    minChars = 3,
  } = options;

  const id = `autocomplete-${++_dropdownSeq}`;

  /** @type {PlaceSuggestion[]} */
  let suggestions = [];
  let highlightIndex = -1;
  let isOpen = false;
  let debounceTimer = null;
  /** @type {AbortController|null} */
  let pendingController = null;

  // --- Dropdown element (appended to body, positioned over the input) ---
  const dropdown = document.createElement('ul');
  dropdown.className = 'autocomplete-dropdown';
  dropdown.id = id;
  dropdown.setAttribute('role', 'listbox');
  dropdown.hidden = true;

  // --- ARIA wiring on the input ---
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', id);
  input.setAttribute('autocomplete', 'off');

  input.addEventListener('input', handleInput);
  input.addEventListener('keydown', handleKeyDown);
  document.addEventListener('click', handleDocumentClick, true);

  // --- Querying ---

  function handleInput() {
    const value = input.value.trim();

    cancelPending();
    if (debounceTimer) clearTimeout(debounceTimer);

    if (value.length < minChars) {
      close();
      return;
    }

    debounceTimer = setTimeout(() => runQuery(value), debounceMs);
  }

  async function runQuery(value) {
    cancelPending();
    pendingController = new AbortController();
    const signal = pendingController.signal;
    const bias = safeBias();

    try {
      const results = await fetchSuggestions(value, bias, { signal });
      if (signal.aborted) return;
      render(Array.isArray(results) ? results.slice(0, maxResults) : []);
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      // Any other failure: close silently, leave input text intact (R1.6)
      close();
    } finally {
      if (pendingController && pendingController.signal === signal) {
        pendingController = null;
      }
    }
  }

  function safeBias() {
    try {
      const b = getLocationBias();
      return b && typeof b.lat === 'number' && typeof b.lng === 'number' ? b : null;
    } catch {
      return null;
    }
  }

  function cancelPending() {
    if (pendingController) {
      pendingController.abort();
      pendingController = null;
    }
  }

  // --- Rendering ---

  function render(items) {
    suggestions = items;
    highlightIndex = -1;

    if (!items.length) {
      close();
      return;
    }

    dropdown.innerHTML = '';
    items.forEach((s, i) => {
      const li = document.createElement('li');
      li.className = 'autocomplete-dropdown__item';
      li.id = `${id}-option-${i}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', 'false');

      const title = document.createElement('span');
      title.className = 'autocomplete-dropdown__title';
      title.textContent = s.title;

      const address = document.createElement('span');
      address.className = 'autocomplete-dropdown__address';
      address.textContent = s.address || '';

      li.appendChild(title);
      li.appendChild(address);

      li.addEventListener('mousemove', () => setHighlight(i));
      li.addEventListener('click', () => select(i));

      dropdown.appendChild(li);
    });

    open();
  }

  function open() {
    if (!dropdown.isConnected) document.body.appendChild(dropdown);
    dropdown.hidden = false;
    isOpen = true;
    input.setAttribute('aria-expanded', 'true');
    position();
  }

  function position() {
    if (typeof input.getBoundingClientRect !== 'function') return;
    const rect = input.getBoundingClientRect();
    dropdown.style.position = 'fixed';
    dropdown.style.top = `${rect.bottom}px`;
    dropdown.style.left = `${rect.left}px`;
    dropdown.style.width = `${rect.width}px`;
  }

  function setHighlight(index) {
    highlightIndex = index;
    const items = dropdown.querySelectorAll('.autocomplete-dropdown__item');
    items.forEach((el, i) => {
      const active = i === index;
      el.classList.toggle('autocomplete-dropdown__item--active', active);
      el.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    if (index >= 0 && items[index]) {
      input.setAttribute('aria-activedescendant', items[index].id);
    } else {
      input.removeAttribute('aria-activedescendant');
    }
  }

  // --- Selection ---

  function select(index) {
    const s = suggestions[index];
    if (!s) return;
    input.value = s.title;
    close();
    if (typeof onSelect === 'function') onSelect(s);
  }

  // --- Keyboard ---

  function handleKeyDown(e) {
    if (!isOpen || suggestions.length === 0) {
      if (e.key === 'Escape') close();
      return;
    }

    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault();
        setHighlight((highlightIndex + 1) % suggestions.length);
        break;
      case 'ArrowUp':
        e.preventDefault();
        setHighlight((highlightIndex - 1 + suggestions.length) % suggestions.length);
        break;
      case 'Enter':
        if (highlightIndex >= 0) {
          e.preventDefault();
          select(highlightIndex);
        }
        break;
      case 'Escape':
        e.preventDefault();
        close();
        break;
      default:
        break;
    }
  }

  function handleDocumentClick(e) {
    if (!isOpen) return;
    if (e.target === input || dropdown.contains(e.target)) return;
    close();
  }

  // --- Public ---

  function close() {
    cancelPending();
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    isOpen = false;
    highlightIndex = -1;
    suggestions = [];
    dropdown.hidden = true;
    dropdown.innerHTML = '';
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    if (dropdown.isConnected) dropdown.remove();
  }

  function destroy() {
    close();
    input.removeEventListener('input', handleInput);
    input.removeEventListener('keydown', handleKeyDown);
    document.removeEventListener('click', handleDocumentClick, true);
  }

  return { close, destroy };
}
