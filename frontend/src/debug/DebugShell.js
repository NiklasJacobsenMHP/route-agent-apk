/**
 * DebugShell — Top-level layout component for the debug view.
 *
 * Renders the global "SIMULATED INPUTS ACTIVE" banner whenever any override
 * is active in the OverrideStore. Provides region containers for child
 * components (map, override panel, inspector).
 *
 * Requirements: R6.2
 * Design: Architecture / DebugShell, Correctness Properties / Property 2
 */

/**
 * @typedef {import('./OverrideStore.js').OverrideStoreInstance} OverrideStoreInstance
 */

/**
 * @typedef {Object} DebugShellInstance
 * @property {HTMLElement} mapRegion - Container for the map view
 * @property {HTMLElement} overrideRegion - Container for the override panel
 * @property {HTMLElement} inspectorRegion - Container for the inspector
 * @property {() => void} destroy - Cleanup subscriptions
 */

/**
 * Creates the DebugShell DOM structure and mounts it into the given container.
 * Subscribes to the OverrideStore to show/hide the global simulation banner.
 *
 * @param {HTMLElement} container - The root element to mount the shell into.
 * @param {OverrideStoreInstance} store - The override store instance.
 * @returns {DebugShellInstance}
 */
export function createDebugShell(container, store) {
  const shell = document.createElement('div');
  shell.className = 'debug-shell';

  // Global simulation banner (R6.2)
  const banner = document.createElement('div');
  banner.className = 'debug-shell__banner';
  banner.setAttribute('role', 'alert');
  banner.setAttribute('aria-live', 'assertive');
  banner.setAttribute('aria-atomic', 'true');

  const bannerText = document.createElement('span');
  bannerText.className = 'debug-shell__banner-text';
  bannerText.textContent = 'SIMULATED INPUTS ACTIVE';

  const clearBtn = document.createElement('button');
  clearBtn.className = 'debug-shell__clear-btn';
  clearBtn.type = 'button';
  clearBtn.textContent = 'Clear All';
  clearBtn.setAttribute('aria-label', 'Clear all simulation overrides');
  clearBtn.addEventListener('click', () => store.clearAll());

  banner.appendChild(bannerText);
  banner.appendChild(clearBtn);

  // Initially hidden
  banner.hidden = true;

  // Main content area
  const content = document.createElement('div');
  content.className = 'debug-shell__content';

  // Map region
  const mapRegion = document.createElement('div');
  mapRegion.className = 'debug-shell__map';
  mapRegion.setAttribute('role', 'region');
  mapRegion.setAttribute('aria-label', 'Map view');

  // Override panel region
  const overrideRegion = document.createElement('aside');
  overrideRegion.className = 'debug-shell__overrides';
  overrideRegion.setAttribute('role', 'complementary');
  overrideRegion.setAttribute('aria-label', 'Simulation overrides');

  // Inspector region
  const inspectorRegion = document.createElement('section');
  inspectorRegion.className = 'debug-shell__inspector';
  inspectorRegion.setAttribute('role', 'region');
  inspectorRegion.setAttribute('aria-label', 'Contract inspector');

  content.appendChild(mapRegion);
  content.appendChild(overrideRegion);

  shell.appendChild(banner);
  shell.appendChild(content);
  shell.appendChild(inspectorRegion);

  container.appendChild(shell);

  // Subscribe to store changes to toggle banner visibility
  function updateBanner(activeOverrides) {
    const hasActive = activeOverrides.length > 0;
    banner.hidden = !hasActive;
  }

  // Set initial state
  updateBanner(store.active());

  // Subscribe for future changes
  const unsubscribe = store.subscribe(updateBanner);

  function destroy() {
    unsubscribe();
    shell.remove();
  }

  return {
    mapRegion,
    overrideRegion,
    inspectorRegion,
    destroy,
  };
}
