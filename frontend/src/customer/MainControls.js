/**
 * MainControls — From/To inputs with dynamic stopovers.
 * Assembles a RouteRequest {origin, destination, stopovers[], vehicle}
 * and emits it on submit. Clean, uncluttered layout with clear
 * add/remove affordances.
 *
 * Requirements: R3.1, R3.2, R3.3, R3.4
 */

/**
 * @typedef {"sporty" | "non-sporty"} VehicleType
 *
 * @typedef {Object} RouteRequest
 * @property {string} [origin] - From location (optional, defaults to detected)
 * @property {string} destination - To location (required)
 * @property {string[]} stopovers - Ordered list of stopovers
 * @property {{ type: VehicleType }} vehicle - Active vehicle profile
 *
 * @typedef {Object} StoredLocation
 * @property {string} name - The selected place name
 * @property {number} lat
 * @property {number} lng
 *
 * @typedef {Object} MainControlsOptions
 * @property {string} [defaultOrigin] - Pre-filled origin value
 * @property {() => VehicleType} getVehicleType - Returns the current vehicle type
 * @property {(request: RouteRequest) => void} onSubmit - Called with the assembled request
 * @property {(input: HTMLInputElement, onSelect: (s: StoredLocation) => void) => {destroy: () => void}} [attachAutocomplete]
 *   Optional factory that wires place autocomplete onto a Location_Input. When
 *   provided, selected places store coordinates that are used for routing.
 *
 * @typedef {Object} MainControlsInstance
 * @property {() => void} destroy - Removes the component from the DOM
 */

/**
 * Creates and mounts MainControls into the given container.
 *
 * @param {HTMLElement} container - The element to mount into (controlsRegion).
 * @param {MainControlsOptions} options
 * @returns {MainControlsInstance}
 */
export function createMainControls(container, options) {
  const { defaultOrigin = '', getVehicleType, onSubmit, attachAutocomplete } = options;

  /** @type {string[]} */
  let stopovers = [];

  // Coordinates captured when a place is chosen from autocomplete, keyed by the
  // input element. Cleared when the driver edits the field by hand, so stale
  // coordinates are never sent for text the driver has since changed.
  /** @type {Map<HTMLInputElement, StoredLocation>} */
  const storedLocations = new Map();

  /** @type {Array<{destroy: () => void}>} */
  const autocompleteInstances = [];

  /**
   * Wires autocomplete + coordinate storage onto a Location_Input (no-op when
   * no factory was provided).
   * @param {HTMLInputElement} input
   */
  function wireAutocomplete(input) {
    if (typeof attachAutocomplete !== 'function') return;
    // Manual edits invalidate any previously selected place's coordinates.
    input.addEventListener('input', () => storedLocations.delete(input));
    const instance = attachAutocomplete(input, (suggestion) => {
      const stored = toStoredLocation(suggestion);
      if (stored) storedLocations.set(input, stored);
    });
    if (instance && typeof instance.destroy === 'function') {
      autocompleteInstances.push(instance);
    }
  }

  /**
   * Maps an autocomplete PlaceSuggestion ({title, position:{lat,lng}}) to a
   * StoredLocation. Tolerates a flat {lat,lng} shape as well. Returns null when
   * coordinates are missing.
   * @param {{title?: string, position?: {lat: number, lng: number}, lat?: number, lng?: number}} suggestion
   * @returns {StoredLocation | null}
   */
  function toStoredLocation(suggestion) {
    if (!suggestion) return null;
    const pos = suggestion.position || suggestion;
    if (typeof pos.lat !== 'number' || typeof pos.lng !== 'number') return null;
    return { name: suggestion.title || '', lat: pos.lat, lng: pos.lng };
  }

  /**
   * Returns the routing value for an input: the stored "lat,lng" if a place was
   * selected, otherwise the trimmed free text.
   * @param {HTMLInputElement} input
   * @returns {string}
   */
  function resolveValue(input) {
    const stored = storedLocations.get(input);
    if (stored) return `${stored.lat},${stored.lng}`;
    return input.value.trim();
  }

  // --- DOM structure ---
  const wrapper = document.createElement('form');
  wrapper.className = 'main-controls';
  wrapper.setAttribute('aria-label', 'Route planning');
  wrapper.addEventListener('submit', handleSubmit);

  // Heading
  const heading = document.createElement('h3');
  heading.className = 'main-controls__heading';
  heading.textContent = 'Plan';
  wrapper.appendChild(heading);

  // Fields container
  const fields = document.createElement('div');
  fields.className = 'main-controls__fields';
  wrapper.appendChild(fields);

  // From input
  const fromGroup = createInputGroup('From', 'origin', defaultOrigin, 'Current location');
  fields.appendChild(fromGroup.wrapper);
  wireAutocomplete(fromGroup.input);

  // Stopovers container
  const stopoversContainer = document.createElement('div');
  stopoversContainer.className = 'main-controls__stopovers';
  stopoversContainer.setAttribute('aria-label', 'Stopovers');
  fields.appendChild(stopoversContainer);

  // Add stopover button
  const addBtn = document.createElement('button');
  addBtn.type = 'button';
  addBtn.className = 'main-controls__add-stopover';
  addBtn.setAttribute('aria-label', 'Add stopover');
  addBtn.textContent = '+ Add stop';
  addBtn.addEventListener('click', addStopover);
  fields.appendChild(addBtn);

  // To input
  const toGroup = createInputGroup('To', 'destination', '', 'Destination');
  fields.appendChild(toGroup.wrapper);
  wireAutocomplete(toGroup.input);

  // Submit button
  const submitBtn = document.createElement('button');
  submitBtn.type = 'submit';
  submitBtn.className = 'main-controls__submit';
  submitBtn.textContent = 'Find route';
  wrapper.appendChild(submitBtn);

  // Mount
  container.innerHTML = '';
  container.appendChild(wrapper);

  // --- Helpers ---

  /**
   * Creates a labeled input group.
   * @param {string} label
   * @param {string} name
   * @param {string} value
   * @param {string} placeholder
   */
  function createInputGroup(label, name, value, placeholder) {
    const groupWrapper = document.createElement('div');
    groupWrapper.className = 'main-controls__group';

    const labelEl = document.createElement('label');
    labelEl.className = 'main-controls__label';
    labelEl.textContent = label;

    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'main-controls__input';
    input.name = name;
    input.value = value;
    input.placeholder = placeholder;
    input.setAttribute('aria-label', label);

    labelEl.appendChild(input);
    groupWrapper.appendChild(labelEl);

    return { wrapper: groupWrapper, input };
  }

  /** Adds a new stopover input at the end of the stopovers list. */
  function addStopover() {
    const index = stopovers.length;
    stopovers.push('');

    const row = document.createElement('div');
    row.className = 'main-controls__stopover-row';
    row.dataset.index = String(index);

    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'main-controls__input main-controls__stopover-input';
    input.placeholder = `Stop ${index + 1}`;
    input.setAttribute('aria-label', `Stopover ${index + 1}`);
    input.addEventListener('input', () => {
      const currentIndex = parseInt(row.dataset.index, 10);
      stopovers[currentIndex] = input.value;
    });

    const removeBtn = document.createElement('button');
    removeBtn.type = 'button';
    removeBtn.className = 'main-controls__remove-stopover';
    removeBtn.setAttribute('aria-label', `Remove stopover ${index + 1}`);
    removeBtn.textContent = '×';
    removeBtn.addEventListener('click', () => removeStopover(row));

    row.appendChild(input);
    row.appendChild(removeBtn);
    stopoversContainer.appendChild(row);

    wireAutocomplete(input);
    input.focus();
  }

  /**
   * Removes a stopover row and re-indexes remaining rows.
   * @param {HTMLElement} row
   */
  function removeStopover(row) {
    const index = parseInt(row.dataset.index, 10);
    stopovers.splice(index, 1);
    row.remove();

    // Re-index remaining rows
    const rows = stopoversContainer.querySelectorAll('.main-controls__stopover-row');
    rows.forEach((r, i) => {
      r.dataset.index = String(i);
      const input = r.querySelector('.main-controls__stopover-input');
      if (input) {
        input.placeholder = `Stop ${i + 1}`;
        input.setAttribute('aria-label', `Stopover ${i + 1}`);
      }
      const btn = r.querySelector('.main-controls__remove-stopover');
      if (btn) {
        btn.setAttribute('aria-label', `Remove stopover ${i + 1}`);
      }
    });
  }

  /**
   * Handles form submission — assembles the RouteRequest.
   * @param {Event} e
   */
  function handleSubmit(e) {
    e.preventDefault();

    // Prefer stored coordinates ("lat,lng") from autocomplete selections,
    // falling back to the free text the driver typed (R4.4).
    const origin = resolveValue(fromGroup.input) || undefined;
    const destination = resolveValue(toGroup.input);

    if (!destination) {
      toGroup.input.focus();
      return;
    }

    // Read current stopover values from the DOM (in order)
    const currentStopovers = [];
    const rows = stopoversContainer.querySelectorAll('.main-controls__stopover-row');
    rows.forEach((row) => {
      const input = row.querySelector('.main-controls__stopover-input');
      const val = input ? resolveValue(input) : '';
      if (val) {
        currentStopovers.push(val);
      }
    });

    /** @type {RouteRequest} */
    const request = {
      destination,
      stopovers: currentStopovers,
      vehicle: { type: getVehicleType() },
    };

    if (origin) {
      request.origin = origin;
    }

    onSubmit(request);
  }

  return {
    destroy() {
      autocompleteInstances.forEach((a) => a.destroy());
      autocompleteInstances.length = 0;
      storedLocations.clear();
      wrapper.removeEventListener('submit', handleSubmit);
      wrapper.remove();
    },
  };
}
