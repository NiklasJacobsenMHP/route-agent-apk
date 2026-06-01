/**
 * LocationOverride — Override editor for simulated location.
 *
 * Allows setting a simulated origin (coordinates or place lookup) that
 * overrides the detected location. Shows a badge while active. Clearing
 * reverts to the real location.
 *
 * Requirements: R1.1, R1.2, R1.3
 * Design: Components and Interfaces / Override editors
 */

/**
 * @typedef {import('./OverrideStore.js').OverrideStoreInstance} OverrideStoreInstance
 */

/**
 * @typedef {Object} LocationOverrideInstance
 * @property {HTMLElement} el - The root element of the component
 * @property {() => void} destroy - Cleanup subscriptions and remove from DOM
 */

/**
 * Creates the LocationOverride component and mounts it into the given container.
 * Subscribes to the OverrideStore to reflect active state via a badge.
 *
 * @param {HTMLElement} container - The element to mount into.
 * @param {OverrideStoreInstance} store - The override store instance.
 * @returns {LocationOverrideInstance}
 */
export function createLocationOverride(container, store) {
  const el = document.createElement('div');
  el.className = 'location-override';

  // Header with title and badge
  const header = document.createElement('div');
  header.className = 'location-override__header';

  const title = document.createElement('h3');
  title.className = 'location-override__title';
  title.textContent = 'Location Override';

  const badge = document.createElement('span');
  badge.className = 'location-override__badge';
  badge.textContent = 'SIMULATED';
  badge.setAttribute('aria-label', 'Location is simulated');
  badge.hidden = true;

  header.appendChild(title);
  header.appendChild(badge);

  // Form for coordinate input
  const form = document.createElement('form');
  form.className = 'location-override__form';
  form.setAttribute('aria-label', 'Set simulated location');

  // Latitude input
  const latGroup = document.createElement('div');
  latGroup.className = 'location-override__field';

  const latLabel = document.createElement('label');
  latLabel.className = 'location-override__label';
  latLabel.textContent = 'Latitude';
  latLabel.htmlFor = 'location-override-lat';

  const latInput = document.createElement('input');
  latInput.className = 'location-override__input';
  latInput.id = 'location-override-lat';
  latInput.type = 'number';
  latInput.step = 'any';
  latInput.min = '-90';
  latInput.max = '90';
  latInput.placeholder = '-90 to 90';
  latInput.setAttribute('aria-label', 'Latitude');

  latGroup.appendChild(latLabel);
  latGroup.appendChild(latInput);

  // Longitude input
  const lngGroup = document.createElement('div');
  lngGroup.className = 'location-override__field';

  const lngLabel = document.createElement('label');
  lngLabel.className = 'location-override__label';
  lngLabel.textContent = 'Longitude';
  lngLabel.htmlFor = 'location-override-lng';

  const lngInput = document.createElement('input');
  lngInput.className = 'location-override__input';
  lngInput.id = 'location-override-lng';
  lngInput.type = 'number';
  lngInput.step = 'any';
  lngInput.min = '-180';
  lngInput.max = '180';
  lngInput.placeholder = '-180 to 180';
  lngInput.setAttribute('aria-label', 'Longitude');

  lngGroup.appendChild(lngLabel);
  lngGroup.appendChild(lngInput);

  // Place name input (optional)
  const nameGroup = document.createElement('div');
  nameGroup.className = 'location-override__field';

  const nameLabel = document.createElement('label');
  nameLabel.className = 'location-override__label';
  nameLabel.textContent = 'Place name (optional)';
  nameLabel.htmlFor = 'location-override-name';

  const nameInput = document.createElement('input');
  nameInput.className = 'location-override__input';
  nameInput.id = 'location-override-name';
  nameInput.type = 'text';
  nameInput.placeholder = 'e.g. Munich, Germany';
  nameInput.setAttribute('aria-label', 'Place name');

  nameGroup.appendChild(nameLabel);
  nameGroup.appendChild(nameInput);

  // Action buttons
  const actions = document.createElement('div');
  actions.className = 'location-override__actions';

  const setBtn = document.createElement('button');
  setBtn.className = 'location-override__set-btn';
  setBtn.type = 'submit';
  setBtn.textContent = 'Set Location';

  const clearBtn = document.createElement('button');
  clearBtn.className = 'location-override__clear-btn';
  clearBtn.type = 'button';
  clearBtn.textContent = 'Clear';
  clearBtn.disabled = true;

  actions.appendChild(setBtn);
  actions.appendChild(clearBtn);

  form.appendChild(latGroup);
  form.appendChild(lngGroup);
  form.appendChild(nameGroup);
  form.appendChild(actions);

  // Current override display
  const status = document.createElement('div');
  status.className = 'location-override__status';
  status.setAttribute('aria-live', 'polite');
  status.hidden = true;

  el.appendChild(header);
  el.appendChild(form);
  el.appendChild(status);

  container.appendChild(el);

  // Form submission handler
  form.addEventListener('submit', (e) => {
    e.preventDefault();

    const lat = parseFloat(latInput.value);
    const lng = parseFloat(lngInput.value);

    if (isNaN(lat) || isNaN(lng)) {
      return;
    }

    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
      return;
    }

    const place = { lat, lng };
    const name = nameInput.value.trim();
    if (name) {
      place.name = name;
    }

    store.setLocation({ place, simulated: true });
  });

  // Clear button handler (R1.3)
  clearBtn.addEventListener('click', () => {
    store.clearLocation();
    latInput.value = '';
    lngInput.value = '';
    nameInput.value = '';
  });

  // Subscribe to store changes to update badge and status
  function updateState(activeOverrides) {
    const isActive = activeOverrides.includes('location');
    badge.hidden = !isActive;
    clearBtn.disabled = !isActive;

    const loc = store.getLocation();
    if (loc) {
      const placeName = loc.place.name ? ` (${loc.place.name})` : '';
      status.textContent = `Active: ${loc.place.lat}, ${loc.place.lng}${placeName}`;
      status.hidden = false;
    } else {
      status.textContent = '';
      status.hidden = true;
    }
  }

  // Set initial state
  updateState(store.active());

  // Subscribe for future changes
  const unsubscribe = store.subscribe(updateState);

  function destroy() {
    unsubscribe();
    el.remove();
  }

  return { el, destroy };
}
