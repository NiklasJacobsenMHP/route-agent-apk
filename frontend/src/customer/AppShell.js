/**
 * AppShell — top-level layout component.
 * Renders the three responsive regions: MapView (primary), OptionsPanel (right),
 * and ControlsDock (adjacent to map). All state is in-memory; no browser storage.
 */

/**
 * Creates the AppShell DOM structure and mounts it into the given container.
 * Returns references to the region containers for child components to mount into.
 *
 * @param {HTMLElement} container - The root element to mount the shell into.
 * @returns {{ mapRegion: HTMLElement, optionsRegion: HTMLElement, controlsRegion: HTMLElement }}
 */
export function createAppShell(container) {
  const shell = document.createElement('div');
  shell.className = 'app-shell';

  // Map region (primary)
  const mapRegion = document.createElement('div');
  mapRegion.className = 'app-shell__map';
  mapRegion.setAttribute('role', 'region');
  mapRegion.setAttribute('aria-label', 'Map view');

  // Options panel (right side)
  const optionsRegion = document.createElement('aside');
  optionsRegion.className = 'app-shell__options';
  optionsRegion.setAttribute('role', 'complementary');
  optionsRegion.setAttribute('aria-label', 'Options panel');

  // Controls dock (adjacent to map)
  const controlsRegion = document.createElement('div');
  controlsRegion.className = 'app-shell__controls';
  controlsRegion.setAttribute('role', 'region');
  controlsRegion.setAttribute('aria-label', 'Navigation controls');

  shell.appendChild(mapRegion);
  shell.appendChild(optionsRegion);
  shell.appendChild(controlsRegion);

  container.appendChild(shell);

  return { mapRegion, optionsRegion, controlsRegion };
}
