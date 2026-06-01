/**
 * ScenarioPresets — Assemble, apply, and manage scenario presets.
 *
 * Allows assembling a preset from the current overrides + routing inputs,
 * applying a preset in one action (with badges shown), and ships built-in
 * presets covering common edge cases. All presets are in-memory for the session.
 *
 * Requirements: R5.1, R5.2, R5.3, R5.4
 * Design: Data Models / Scenario preset
 */

/**
 * @typedef {import('./OverrideStore.js').OverrideStoreInstance} OverrideStoreInstance
 */

/**
 * @typedef {Object} ScenarioPreset
 * @property {string} name
 * @property {Partial<import('./OverrideStore.js')>} overrides
 * @property {{ destination?: { lat: number, lng: number, name?: string }; intent?: string; vehicleType?: "sporty" | "non-sporty" }} [routingInputs]
 */

/**
 * Built-in presets covering common edge cases (R5.3).
 * @returns {ScenarioPreset[]}
 */
export function getBuiltInPresets() {
  return [
    {
      name: 'Cold tires on a fun route',
      overrides: {
        telemetry: { mode: 'values', engine_temp_c: 40, tire_temp_c: 10, simulated: true },
      },
      routingInputs: { intent: 'fun' },
    },
    {
      name: 'Rain on a fun route',
      overrides: {
        weather: { category: 'high', segment: { start: 0, end: 1 }, simulated: true },
      },
      routingInputs: { intent: 'fun' },
    },
    {
      name: 'Missing telemetry',
      overrides: {
        telemetry: { mode: 'absent', simulated: true },
      },
    },
    {
      name: 'Non-fun route (overrides ignored by gating)',
      overrides: {},
      routingInputs: { intent: 'efficient', vehicleType: 'non-sporty' },
    },
  ];
}

/**
 * Assembles a preset from the current store state and optional routing inputs (R5.1).
 *
 * @param {string} name - Name for the preset
 * @param {OverrideStoreInstance} store - The override store to snapshot
 * @param {{ destination?: object; intent?: string; vehicleType?: "sporty" | "non-sporty" }} [routingInputs]
 * @returns {ScenarioPreset}
 */
export function assemblePreset(name, store, routingInputs) {
  const overrides = {};

  const location = store.getLocation();
  if (location) {
    overrides.location = { ...location };
  }

  const weather = store.getWeather();
  if (weather) {
    overrides.weather = { ...weather };
  }

  const telemetry = store.getTelemetry();
  if (telemetry) {
    overrides.telemetry = { ...telemetry };
  }

  const preset = { name, overrides };

  if (routingInputs && Object.keys(routingInputs).length > 0) {
    preset.routingInputs = { ...routingInputs };
  }

  return preset;
}

/**
 * Applies a preset to the store in one action (R5.2).
 * Sets all overrides from the preset and ensures badges are shown.
 *
 * @param {ScenarioPreset} preset - The preset to apply
 * @param {OverrideStoreInstance} store - The override store to apply to
 */
export function applyPreset(preset, store) {
  // Clear existing overrides first to ensure a clean slate
  store.clearAll();

  // Apply each override from the preset
  if (preset.overrides.location) {
    store.setLocation(preset.overrides.location);
  }

  if (preset.overrides.weather) {
    store.setWeather(preset.overrides.weather);
  }

  if (preset.overrides.telemetry) {
    store.setTelemetry(preset.overrides.telemetry);
  }
}

/**
 * @typedef {Object} ScenarioPresetsInstance
 * @property {HTMLElement} el - The root DOM element
 * @property {() => ScenarioPreset[]} getPresets - Get all presets (built-in + user)
 * @property {(preset: ScenarioPreset) => void} addPreset - Add a user preset
 * @property {() => void} destroy - Cleanup subscriptions and remove from DOM
 */

/**
 * Creates the ScenarioPresets UI component and mounts it into the given container.
 * Provides built-in presets and allows assembling new ones from current state.
 *
 * @param {HTMLElement} container - The element to mount into.
 * @param {OverrideStoreInstance} store - The override store instance.
 * @param {{ onRoutingInputsChange?: (inputs: object) => void }} [options]
 * @returns {ScenarioPresetsInstance}
 */
export function createScenarioPresets(container, store, options = {}) {
  /** @type {ScenarioPreset[]} */
  const userPresets = [];
  const builtInPresets = getBuiltInPresets();

  const el = document.createElement('div');
  el.className = 'scenario-presets';

  // Header
  const header = document.createElement('div');
  header.className = 'scenario-presets__header';

  const title = document.createElement('h3');
  title.className = 'scenario-presets__title';
  title.textContent = 'Scenario Presets';

  header.appendChild(title);

  // Preset list
  const listSection = document.createElement('div');
  listSection.className = 'scenario-presets__list-section';

  const listLabel = document.createElement('span');
  listLabel.className = 'scenario-presets__list-label';
  listLabel.textContent = 'Built-in';

  const presetList = document.createElement('ul');
  presetList.className = 'scenario-presets__list';
  presetList.setAttribute('role', 'list');
  presetList.setAttribute('aria-label', 'Scenario presets');

  listSection.appendChild(listLabel);
  listSection.appendChild(presetList);

  // User presets section
  const userSection = document.createElement('div');
  userSection.className = 'scenario-presets__user-section';
  userSection.hidden = true;

  const userLabel = document.createElement('span');
  userLabel.className = 'scenario-presets__list-label';
  userLabel.textContent = 'Custom';

  const userList = document.createElement('ul');
  userList.className = 'scenario-presets__list scenario-presets__list--user';
  userList.setAttribute('role', 'list');
  userList.setAttribute('aria-label', 'Custom presets');

  userSection.appendChild(userLabel);
  userSection.appendChild(userList);

  // Save current state as preset
  const saveSection = document.createElement('div');
  saveSection.className = 'scenario-presets__save-section';

  const saveInput = document.createElement('input');
  saveInput.className = 'scenario-presets__save-input';
  saveInput.type = 'text';
  saveInput.placeholder = 'Preset name…';
  saveInput.setAttribute('aria-label', 'New preset name');

  const saveBtn = document.createElement('button');
  saveBtn.className = 'scenario-presets__save-btn';
  saveBtn.type = 'button';
  saveBtn.textContent = 'Save Current';
  saveBtn.setAttribute('aria-label', 'Save current overrides as a preset');

  saveSection.appendChild(saveInput);
  saveSection.appendChild(saveBtn);

  el.appendChild(header);
  el.appendChild(listSection);
  el.appendChild(userSection);
  el.appendChild(saveSection);

  container.appendChild(el);

  // --- Render preset items ---

  function createPresetItem(preset, listEl) {
    const li = document.createElement('li');
    li.className = 'scenario-presets__item';

    const nameSpan = document.createElement('span');
    nameSpan.className = 'scenario-presets__item-name';
    nameSpan.textContent = preset.name;

    const applyBtn = document.createElement('button');
    applyBtn.className = 'scenario-presets__apply-btn';
    applyBtn.type = 'button';
    applyBtn.textContent = 'Apply';
    applyBtn.setAttribute('aria-label', `Apply preset: ${preset.name}`);

    applyBtn.addEventListener('click', () => {
      applyPreset(preset, store);
      // Notify about routing inputs if the preset has them
      if (preset.routingInputs && options.onRoutingInputsChange) {
        options.onRoutingInputsChange(preset.routingInputs);
      }
    });

    li.appendChild(nameSpan);
    li.appendChild(applyBtn);
    listEl.appendChild(li);
  }

  // Render built-in presets
  for (const preset of builtInPresets) {
    createPresetItem(preset, presetList);
  }

  // --- Save handler (R5.1) ---

  saveBtn.addEventListener('click', () => {
    const name = saveInput.value.trim();
    if (!name) return;

    const preset = assemblePreset(name, store);
    userPresets.push(preset);
    createPresetItem(preset, userList);
    userSection.hidden = false;
    saveInput.value = '';
  });

  // Allow Enter key to save
  saveInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      saveBtn.click();
    }
  });

  // --- Public API ---

  function getPresets() {
    return [...builtInPresets, ...userPresets];
  }

  function addPreset(preset) {
    userPresets.push(preset);
    createPresetItem(preset, userList);
    userSection.hidden = false;
  }

  function destroy() {
    el.remove();
  }

  return { el, getPresets, addPreset, destroy };
}
