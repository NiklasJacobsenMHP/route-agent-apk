/**
 * WeatherOverride — Override editor for simulated weather conditions.
 *
 * Allows injecting simulated weather by risk category and an affected segment
 * (start/end as route percentages 0–1) for the next routing request. Shows a
 * badge while active. Disabling reverts to the real weather source or
 * `weather_checked=false`.
 *
 * Requirements: R2.1, R2.2, R2.3
 * Design: Components and Interfaces / Override editors
 */

/**
 * @typedef {import('./OverrideStore.js').OverrideStoreInstance} OverrideStoreInstance
 */

const RISK_CATEGORIES = ['low', 'moderate', 'high', 'severe'];

/**
 * @typedef {Object} WeatherOverrideInstance
 * @property {HTMLElement} el - The root DOM element
 * @property {() => void} destroy - Cleanup subscriptions and remove from DOM
 */

/**
 * Creates the WeatherOverride editor and mounts it into the given container.
 * Subscribes to the OverrideStore to reflect active state and badge.
 *
 * @param {HTMLElement} container - The element to mount into.
 * @param {OverrideStoreInstance} store - The override store instance.
 * @returns {WeatherOverrideInstance}
 */
export function createWeatherOverride(container, store) {
  const el = document.createElement('div');
  el.className = 'weather-override';

  // Header with title and badge
  const header = document.createElement('div');
  header.className = 'weather-override__header';

  const title = document.createElement('h3');
  title.className = 'weather-override__title';
  title.textContent = 'Weather';

  const badge = document.createElement('span');
  badge.className = 'weather-override__badge';
  badge.textContent = 'SIMULATED';
  badge.setAttribute('aria-label', 'Weather override active');
  badge.hidden = true;

  header.appendChild(title);
  header.appendChild(badge);

  // Form controls
  const form = document.createElement('div');
  form.className = 'weather-override__form';

  // Category select
  const categoryLabel = document.createElement('label');
  categoryLabel.className = 'weather-override__label';
  categoryLabel.textContent = 'Risk Category';

  const categorySelect = document.createElement('select');
  categorySelect.className = 'weather-override__select';
  categorySelect.setAttribute('aria-label', 'Weather risk category');

  for (const cat of RISK_CATEGORIES) {
    const option = document.createElement('option');
    option.value = cat;
    option.textContent = cat.charAt(0).toUpperCase() + cat.slice(1);
    categorySelect.appendChild(option);
  }

  categoryLabel.appendChild(categorySelect);

  // Segment start
  const startLabel = document.createElement('label');
  startLabel.className = 'weather-override__label';
  startLabel.textContent = 'Segment Start';

  const startInput = document.createElement('input');
  startInput.className = 'weather-override__input';
  startInput.type = 'number';
  startInput.min = '0';
  startInput.max = '1';
  startInput.step = '0.05';
  startInput.value = '0';
  startInput.setAttribute('aria-label', 'Segment start (0–1)');

  startLabel.appendChild(startInput);

  // Segment end
  const endLabel = document.createElement('label');
  endLabel.className = 'weather-override__label';
  endLabel.textContent = 'Segment End';

  const endInput = document.createElement('input');
  endInput.className = 'weather-override__input';
  endInput.type = 'number';
  endInput.min = '0';
  endInput.max = '1';
  endInput.step = '0.05';
  endInput.value = '1';
  endInput.setAttribute('aria-label', 'Segment end (0–1)');

  endLabel.appendChild(endInput);

  form.appendChild(categoryLabel);
  form.appendChild(startLabel);
  form.appendChild(endLabel);

  // Action buttons
  const actions = document.createElement('div');
  actions.className = 'weather-override__actions';

  const applyBtn = document.createElement('button');
  applyBtn.className = 'weather-override__apply-btn';
  applyBtn.type = 'button';
  applyBtn.textContent = 'Apply';
  applyBtn.setAttribute('aria-label', 'Apply weather override');

  const clearBtn = document.createElement('button');
  clearBtn.className = 'weather-override__clear-btn';
  clearBtn.type = 'button';
  clearBtn.textContent = 'Disable';
  clearBtn.setAttribute('aria-label', 'Disable weather override');
  clearBtn.disabled = true;

  actions.appendChild(applyBtn);
  actions.appendChild(clearBtn);

  el.appendChild(header);
  el.appendChild(form);
  el.appendChild(actions);

  container.appendChild(el);

  // --- Event handlers ---

  applyBtn.addEventListener('click', () => {
    const category = categorySelect.value;
    const start = parseFloat(startInput.value);
    const end = parseFloat(endInput.value);

    store.setWeather({
      category,
      segment: { start, end },
      simulated: true,
    });
  });

  clearBtn.addEventListener('click', () => {
    store.clearWeather();
  });

  // --- Store subscription ---

  function updateState(activeOverrides) {
    const isActive = activeOverrides.includes('weather');
    badge.hidden = !isActive;
    clearBtn.disabled = !isActive;

    if (isActive) {
      el.classList.add('weather-override--active');
    } else {
      el.classList.remove('weather-override--active');
    }
  }

  // Sync with current store state
  updateState(store.active());

  // Also sync form fields when weather override is already set
  const current = store.getWeather();
  if (current) {
    categorySelect.value = current.category;
    startInput.value = String(current.segment.start);
    endInput.value = String(current.segment.end);
  }

  const unsubscribe = store.subscribe(updateState);

  function destroy() {
    unsubscribe();
    el.remove();
  }

  return { el, destroy };
}
