/**
 * CarSelector — Two side-by-side car cards (non-sporty, sporty).
 * Exactly one card is selected at all times (default: non-sporty).
 * Selection transitions are atomic: the outgoing highlight is removed
 * before or simultaneously with applying the incoming highlight —
 * never two highlighted at once.
 *
 * Replaces the old vehicle-profile selector.
 */

/** @typedef {"sporty" | "non-sporty"} VehicleType */

/**
 * @typedef {Object} CarSelectorInstance
 * @property {() => VehicleType} getVehicleType - Returns the currently selected vehicle type.
 * @property {(listener: (type: VehicleType) => void) => () => void} subscribe - Subscribe to selection changes. Returns an unsubscribe function.
 * @property {() => void} destroy - Removes the component from the DOM.
 */

/**
 * Creates and mounts the CarSelector into the given container.
 *
 * @param {HTMLElement} container - The element to mount into (optionsRegion).
 * @param {{ defaultType?: VehicleType }} [options]
 * @returns {CarSelectorInstance}
 */
export function createCarSelector(container, options = {}) {
  const defaultType = options.defaultType || 'non-sporty';

  /** @type {VehicleType} */
  let currentType = defaultType;

  /** @type {Set<(type: VehicleType) => void>} */
  const listeners = new Set();

  // --- DOM structure ---
  const wrapper = document.createElement('div');
  wrapper.className = 'car-selector';
  wrapper.setAttribute('role', 'radiogroup');
  wrapper.setAttribute('aria-label', 'Vehicle type');

  const heading = document.createElement('h3');
  heading.className = 'car-selector__heading';
  heading.textContent = 'Car Type';
  wrapper.appendChild(heading);

  const cardContainer = document.createElement('div');
  cardContainer.className = 'car-selector__cards';
  wrapper.appendChild(cardContainer);

  /** @type {Map<VehicleType, HTMLElement>} */
  const cards = new Map();

  const cardData = [
    { type: /** @type {VehicleType} */ ('non-sporty'), label: 'Comfort', emoji: '🚗' },
    { type: /** @type {VehicleType} */ ('sporty'), label: 'Sport', emoji: '🏎️' },
  ];

  for (const { type, label, emoji } of cardData) {
    const card = document.createElement('button');
    card.className = 'car-selector__card';
    card.setAttribute('role', 'radio');
    card.setAttribute('aria-checked', String(type === currentType));
    card.setAttribute('aria-label', `${label} vehicle`);
    card.dataset.vehicleType = type;

    if (type === currentType) {
      card.classList.add('car-selector__card--selected');
    }

    const image = document.createElement('span');
    image.className = 'car-selector__image';
    image.setAttribute('aria-hidden', 'true');
    image.textContent = emoji;

    const name = document.createElement('span');
    name.className = 'car-selector__label';
    name.textContent = label;

    card.appendChild(image);
    card.appendChild(name);
    cardContainer.appendChild(card);
    cards.set(type, card);

    card.addEventListener('click', () => selectType(type));
  }

  /**
   * Atomically transitions selection from the current type to the new type.
   * Removes outgoing highlight before applying incoming highlight.
   * @param {VehicleType} newType
   */
  function selectType(newType) {
    if (newType === currentType) return;

    const outgoing = cards.get(currentType);
    const incoming = cards.get(newType);

    // Atomic transition: remove outgoing first, then apply incoming
    if (outgoing) {
      outgoing.classList.remove('car-selector__card--selected');
      outgoing.setAttribute('aria-checked', 'false');
    }

    if (incoming) {
      incoming.classList.add('car-selector__card--selected');
      incoming.setAttribute('aria-checked', 'true');
    }

    currentType = newType;

    // Notify subscribers
    for (const listener of listeners) {
      listener(currentType);
    }
  }

  // Mount
  container.innerHTML = '';
  container.appendChild(wrapper);

  return {
    getVehicleType() {
      return currentType;
    },

    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },

    destroy() {
      wrapper.remove();
      listeners.clear();
    },
  };
}
