/**
 * TelemetryOverride — Override editor for vehicle telemetry simulation.
 *
 * Three modes:
 *   1. Real (no override) — use real telemetry if available, or none
 *   2. Simulated values — developer sets engine_temp_c, tire_temp_c, ambient_temp_c
 *   3. Absent — explicitly no telemetry, exercises `thermal_checked=false` path
 *
 * Shows a badge while simulated (either "values" or "absent" mode).
 * Clearing sends no telemetry (or real if available).
 *
 * Requirements: R3.1, R3.2, R3.3, R3.4
 * Design: Components and Interfaces / Override editors, Correctness Properties / Property 5
 */

/**
 * @typedef {import('./OverrideStore.js').OverrideStoreInstance} OverrideStoreInstance
 */

/**
 * @typedef {Object} TelemetryOverrideInstance
 * @property {HTMLElement} el - The root DOM element
 * @property {() => void} destroy - Cleanup subscriptions and remove from DOM
 */

/**
 * Creates the TelemetryOverride editor and mounts it into the given container.
 * Subscribes to the OverrideStore to reflect current telemetry override state.
 *
 * @param {HTMLElement} container - The element to mount into.
 * @param {OverrideStoreInstance} store - The override store instance.
 * @returns {TelemetryOverrideInstance}
 */
export function createTelemetryOverride(container, store) {
  const el = document.createElement('div');
  el.className = 'telemetry-override';

  // Header with title and badge
  const header = document.createElement('div');
  header.className = 'telemetry-override__header';

  const title = document.createElement('h3');
  title.className = 'telemetry-override__title';
  title.textContent = 'Vehicle Telemetry';

  const badge = document.createElement('span');
  badge.className = 'telemetry-override__badge';
  badge.textContent = 'SIMULATED';
  badge.setAttribute('aria-label', 'Telemetry is simulated');
  badge.hidden = true;

  header.appendChild(title);
  header.appendChild(badge);

  // Mode selector
  const modeGroup = document.createElement('fieldset');
  modeGroup.className = 'telemetry-override__mode-group';

  const legend = document.createElement('legend');
  legend.className = 'telemetry-override__legend';
  legend.textContent = 'Telemetry mode';
  modeGroup.appendChild(legend);

  const modes = [
    { value: 'real', label: 'Real (no override)' },
    { value: 'values', label: 'Simulated values' },
    { value: 'absent', label: 'Absent (no telemetry)' },
  ];

  const radioInputs = {};

  modes.forEach(({ value, label }) => {
    const wrapper = document.createElement('label');
    wrapper.className = 'telemetry-override__radio-label';

    const input = document.createElement('input');
    input.type = 'radio';
    input.name = 'telemetry-mode';
    input.value = value;
    input.className = 'telemetry-override__radio';
    if (value === 'real') input.checked = true;

    radioInputs[value] = input;

    const text = document.createTextNode(label);
    wrapper.appendChild(input);
    wrapper.appendChild(text);
    modeGroup.appendChild(wrapper);
  });

  // Value inputs (shown only in "values" mode)
  const valuesPanel = document.createElement('div');
  valuesPanel.className = 'telemetry-override__values-panel';
  valuesPanel.hidden = true;

  const fields = [
    { id: 'engine_temp_c', label: 'Engine temp (°C)', required: true, defaultVal: '80' },
    { id: 'tire_temp_c', label: 'Tire temp (°C)', required: true, defaultVal: '25' },
    { id: 'ambient_temp_c', label: 'Ambient temp (°C)', required: false, defaultVal: '' },
  ];

  const inputs = {};

  fields.forEach(({ id, label, required, defaultVal }) => {
    const fieldWrapper = document.createElement('div');
    fieldWrapper.className = 'telemetry-override__field';

    const fieldLabel = document.createElement('label');
    fieldLabel.className = 'telemetry-override__field-label';
    fieldLabel.textContent = label + (required ? ' *' : '');
    fieldLabel.setAttribute('for', `telemetry-${id}`);

    const fieldInput = document.createElement('input');
    fieldInput.type = 'number';
    fieldInput.id = `telemetry-${id}`;
    fieldInput.className = 'telemetry-override__input';
    fieldInput.value = defaultVal;
    fieldInput.placeholder = required ? 'Required' : 'Optional';
    if (required) fieldInput.required = true;

    inputs[id] = fieldInput;

    fieldWrapper.appendChild(fieldLabel);
    fieldWrapper.appendChild(fieldInput);
    valuesPanel.appendChild(fieldWrapper);
  });

  // Apply button (for values mode)
  const applyBtn = document.createElement('button');
  applyBtn.type = 'button';
  applyBtn.className = 'telemetry-override__apply-btn';
  applyBtn.textContent = 'Apply';
  applyBtn.setAttribute('aria-label', 'Apply telemetry override');
  valuesPanel.appendChild(applyBtn);

  // Clear button
  const clearBtn = document.createElement('button');
  clearBtn.type = 'button';
  clearBtn.className = 'telemetry-override__clear-btn';
  clearBtn.textContent = 'Clear Override';
  clearBtn.setAttribute('aria-label', 'Clear telemetry override');
  clearBtn.hidden = true;

  el.appendChild(header);
  el.appendChild(modeGroup);
  el.appendChild(valuesPanel);
  el.appendChild(clearBtn);

  container.appendChild(el);

  // --- Behavior ---

  function getSelectedMode() {
    for (const [value, input] of Object.entries(radioInputs)) {
      if (input.checked) return value;
    }
    return 'real';
  }

  function updateUI() {
    const currentMode = getSelectedMode();
    valuesPanel.hidden = currentMode !== 'values';

    const telemetry = store.getTelemetry();
    const isSimulated = telemetry !== undefined;
    badge.hidden = !isSimulated;
    clearBtn.hidden = !isSimulated;
  }

  function applyOverride() {
    const mode = getSelectedMode();

    if (mode === 'real') {
      store.clearTelemetry();
    } else if (mode === 'absent') {
      store.setTelemetry({ mode: 'absent', simulated: true });
    } else if (mode === 'values') {
      const engineVal = inputs.engine_temp_c.value.trim();
      const tireVal = inputs.tire_temp_c.value.trim();
      const ambientVal = inputs.ambient_temp_c.value.trim();

      if (!engineVal || !tireVal) return; // required fields

      const override = {
        mode: 'values',
        engine_temp_c: parseFloat(engineVal),
        tire_temp_c: parseFloat(tireVal),
        simulated: true,
      };

      if (ambientVal) {
        override.ambient_temp_c = parseFloat(ambientVal);
      }

      store.setTelemetry(override);
    }
  }

  function handleModeChange() {
    const mode = getSelectedMode();
    updateUI();

    // For "absent" mode, apply immediately (no values to fill in)
    if (mode === 'absent') {
      applyOverride();
    } else if (mode === 'real') {
      store.clearTelemetry();
    }
    // For "values" mode, wait for the user to click Apply
  }

  function handleClear() {
    store.clearTelemetry();
    radioInputs.real.checked = true;
    updateUI();
  }

  // Event listeners
  Object.values(radioInputs).forEach((input) => {
    input.addEventListener('change', handleModeChange);
  });

  applyBtn.addEventListener('click', applyOverride);
  clearBtn.addEventListener('click', handleClear);

  // Subscribe to store to keep UI in sync (e.g. when clearAll is called externally)
  function handleStoreChange() {
    const telemetry = store.getTelemetry();
    const isSimulated = telemetry !== undefined;

    badge.hidden = !isSimulated;
    clearBtn.hidden = !isSimulated;

    if (!isSimulated) {
      radioInputs.real.checked = true;
      valuesPanel.hidden = true;
    } else if (telemetry.mode === 'absent') {
      radioInputs.absent.checked = true;
      valuesPanel.hidden = true;
    } else if (telemetry.mode === 'values') {
      radioInputs.values.checked = true;
      valuesPanel.hidden = false;
      inputs.engine_temp_c.value = String(telemetry.engine_temp_c);
      inputs.tire_temp_c.value = String(telemetry.tire_temp_c);
      inputs.ambient_temp_c.value = telemetry.ambient_temp_c != null ? String(telemetry.ambient_temp_c) : '';
    }
  }

  const unsubscribe = store.subscribe(handleStoreChange);

  // Set initial UI state from store (in case store already has telemetry set)
  handleStoreChange();

  function destroy() {
    unsubscribe();
    Object.values(radioInputs).forEach((input) => {
      input.removeEventListener('change', handleModeChange);
    });
    applyBtn.removeEventListener('click', applyOverride);
    clearBtn.removeEventListener('click', handleClear);
    el.remove();
  }

  return { el, destroy };
}
