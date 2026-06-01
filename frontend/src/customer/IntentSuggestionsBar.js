/**
 * IntentSuggestionsBar — route-modification chips shown after a route exists.
 *
 * Renders four intent chips (scenic, fun, blend, comfort). Selecting a chip
 * triggers a route-modification request via `onIntentSelect(intent)`; while that
 * promise is pending all chips are disabled and the selected chip shows a spinner.
 * On resolve (success or failure) the chips re-enable so the driver can try again.
 *
 * Requirements: R2.1, R2.3, R2.4, R2.5, R2.6, R2.7
 */

import './intent-suggestions.css';

/** @typedef {'scenic' | 'fun' | 'blend' | 'comfort'} IntentType */

const INTENTS = [
  { type: 'scenic', label: 'Scenic' },
  { type: 'fun', label: 'Fun' },
  { type: 'blend', label: 'Balanced' },
  { type: 'comfort', label: 'Comfort' },
];

/**
 * @typedef {Object} IntentSuggestionsBarOptions
 * @property {HTMLElement} container - Element to render chips into
 * @property {(intent: IntentType) => (Promise<void>|void)} onIntentSelect
 *
 * @typedef {Object} IntentSuggestionsBarInstance
 * @property {() => void} show
 * @property {() => void} hide
 * @property {() => boolean} isVisible
 * @property {(intent: IntentType) => void} setLoading
 * @property {() => void} clearLoading
 * @property {() => void} destroy
 */

/**
 * Creates the IntentSuggestionsBar.
 * @param {IntentSuggestionsBarOptions} options
 * @returns {IntentSuggestionsBarInstance}
 */
export function createIntentSuggestionsBar(options) {
  const { container, onIntentSelect } = options;

  let isLoading = false;

  const bar = document.createElement('div');
  bar.className = 'intent-suggestions';
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Make this route scenic, fun, balanced, or comfortable');
  bar.hidden = true;

  const label = document.createElement('span');
  label.className = 'intent-suggestions__label';
  label.textContent = 'Make it';
  bar.appendChild(label);

  /** @type {Map<IntentType, HTMLButtonElement>} */
  const chips = new Map();

  INTENTS.forEach(({ type, label: text }) => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'intent-suggestions__chip';
    chip.dataset.intent = type;
    chip.setAttribute('aria-label', `Make this route ${text.toLowerCase()}`);

    const labelSpan = document.createElement('span');
    labelSpan.className = 'intent-suggestions__chip-label';
    labelSpan.textContent = text;
    chip.appendChild(labelSpan);

    chip.addEventListener('click', () => handleClick(type));
    chips.set(type, chip);
    bar.appendChild(chip);
  });

  container.appendChild(bar);

  async function handleClick(intent) {
    if (isLoading) return; // R2.4 — prevent concurrent modification requests
    setLoading(intent);
    try {
      await onIntentSelect(intent);
    } catch {
      // Failure is surfaced by RouteController's status; chips simply re-enable.
    } finally {
      clearLoading();
    }
  }

  function show() {
    bar.hidden = false;
  }

  function hide() {
    bar.hidden = true;
  }

  function isVisible() {
    return !bar.hidden;
  }

  /**
   * Disables all chips and marks the selected one as loading.
   * @param {IntentType} intent
   */
  function setLoading(intent) {
    isLoading = true;
    for (const [type, chip] of chips) {
      chip.disabled = true;
      chip.classList.toggle('intent-suggestions__chip--loading', type === intent);
      if (type === intent) chip.setAttribute('aria-busy', 'true');
    }
  }

  /** Re-enables all chips and removes any loading state. */
  function clearLoading() {
    isLoading = false;
    for (const chip of chips.values()) {
      chip.disabled = false;
      chip.classList.remove('intent-suggestions__chip--loading');
      chip.removeAttribute('aria-busy');
    }
  }

  function destroy() {
    bar.remove();
    chips.clear();
  }

  return { show, hide, isVisible, setLoading, clearLoading, destroy };
}
