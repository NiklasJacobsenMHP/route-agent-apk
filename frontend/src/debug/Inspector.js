/**
 * Inspector — Renders the full routing contract verbatim, including all
 * internal fields hidden from the customer frontend.
 *
 * Displays: per-axis scores, weights, intent, assumed_default, iterations,
 * degraded, advisories, weather_checked, thermal_checked, warmup_waypoint.
 * Also renders the route on a map with via markers.
 * On failure, shows the structured error in full.
 * Visually separated from customer-facing presentation (R4.4).
 *
 * Requirements: R4.1, R4.2, R4.3, R4.4
 * Design: Components and Interfaces / Inspector, Correctness Properties / Property 4
 */

import './inspector.css';

/**
 * @typedef {Object} InspectorInstance
 * @property {(contract: object|null) => void} setContract - Render a contract
 * @property {(error: object|null) => void} setError - Render a structured error
 * @property {() => HTMLElement} getElement - Get the root element
 * @property {() => void} destroy - Cleanup
 */

/**
 * @typedef {Object} InspectorDeps
 * @property {HTMLElement} container - The DOM element to mount into
 * @property {(container: HTMLElement, route: object) => { destroy: () => void }} [createMapFn] - Injectable map factory for testing
 */

/**
 * Creates and mounts the Inspector into the given container.
 *
 * @param {InspectorDeps} deps
 * @returns {InspectorInstance}
 */
export function createInspector(deps) {
  const { container, createMapFn } = deps;

  const root = document.createElement('div');
  root.className = 'inspector';
  root.setAttribute('data-developer-panel', 'true');

  // Header with collapse control
  const header = document.createElement('div');
  header.className = 'inspector__header';

  const title = document.createElement('h2');
  title.className = 'inspector__title';
  title.textContent = 'Contract Inspector';

  const devBadge = document.createElement('span');
  devBadge.className = 'inspector__dev-badge';
  devBadge.textContent = 'DEVELOPER ONLY';
  devBadge.setAttribute('aria-label', 'Developer-only content, not shown to customers');

  const collapseBtn = document.createElement('button');
  collapseBtn.className = 'inspector__collapse-btn';
  collapseBtn.type = 'button';
  collapseBtn.textContent = '▼';
  collapseBtn.setAttribute('aria-label', 'Toggle inspector panel');
  collapseBtn.setAttribute('aria-expanded', 'true');

  header.appendChild(title);
  header.appendChild(devBadge);
  header.appendChild(collapseBtn);

  // Body (collapsible)
  const body = document.createElement('div');
  body.className = 'inspector__body';

  // Map section (independent panel per R4.2)
  const mapSection = document.createElement('div');
  mapSection.className = 'inspector__map-section';
  mapSection.setAttribute('role', 'region');
  mapSection.setAttribute('aria-label', 'Route map');

  const mapContainer = document.createElement('div');
  mapContainer.className = 'inspector__map-container';
  mapSection.appendChild(mapContainer);

  // Contract section
  const contractSection = document.createElement('div');
  contractSection.className = 'inspector__contract-section';
  contractSection.setAttribute('role', 'region');
  contractSection.setAttribute('aria-label', 'Contract details');

  // Error section (hidden by default)
  const errorSection = document.createElement('div');
  errorSection.className = 'inspector__error-section';
  errorSection.setAttribute('role', 'alert');
  errorSection.setAttribute('aria-live', 'assertive');
  errorSection.hidden = true;

  body.appendChild(mapSection);
  body.appendChild(contractSection);
  body.appendChild(errorSection);

  root.appendChild(header);
  root.appendChild(body);

  container.appendChild(root);

  let collapsed = false;
  let currentMapInstance = null;

  // Collapse toggle
  collapseBtn.addEventListener('click', () => {
    collapsed = !collapsed;
    body.hidden = collapsed;
    collapseBtn.textContent = collapsed ? '▶' : '▼';
    collapseBtn.setAttribute('aria-expanded', String(!collapsed));
  });

  /**
   * Renders the full contract into the contract section.
   * All internal fields are shown verbatim — nothing is hidden.
   *
   * @param {object|null} contract
   */
  function setContract(contract) {
    // Clear error when we have a valid contract
    errorSection.hidden = true;
    errorSection.innerHTML = '';

    if (!contract) {
      contractSection.innerHTML = '<p class="inspector__empty">No contract available</p>';
      clearMap();
      return;
    }

    contractSection.innerHTML = '';

    // Render shaping section (scores, weights, intent, assumed_default, iterations, degraded)
    if (contract.shaping) {
      const shapingEl = renderShaping(contract.shaping);
      contractSection.appendChild(shapingEl);
    }

    // Render advisories
    const advisoriesEl = renderAdvisories(contract.advisories);
    contractSection.appendChild(advisoriesEl);

    // Render flags (weather_checked, thermal_checked, warmup_waypoint)
    const flagsEl = renderFlags(contract);
    contractSection.appendChild(flagsEl);

    // Render route on map with via markers (R4.2)
    if (contract.route) {
      renderRouteOnMap(contract.route);
    } else {
      clearMap();
    }
  }

  /**
   * Renders a structured error in full (R4.3).
   * Map failure does not suppress the inspector.
   *
   * @param {object|null} error
   */
  function setError(error) {
    if (!error) {
      errorSection.hidden = true;
      errorSection.innerHTML = '';
      return;
    }

    errorSection.hidden = false;
    errorSection.innerHTML = '';

    const errorHeader = document.createElement('h3');
    errorHeader.className = 'inspector__error-header';
    errorHeader.textContent = 'Routing Error';

    const errorContent = document.createElement('pre');
    errorContent.className = 'inspector__error-content';
    errorContent.textContent = JSON.stringify(error, null, 2);

    errorSection.appendChild(errorHeader);
    errorSection.appendChild(errorContent);

    // Clear contract section on error but keep inspector visible (R4.3)
    contractSection.innerHTML = '<p class="inspector__empty">No contract — see error above</p>';
  }

  /**
   * Renders the shaping block: per-axis scores, weights, intent, assumed_default,
   * iterations, degraded.
   */
  function renderShaping(shaping) {
    const section = document.createElement('div');
    section.className = 'inspector__section';

    const heading = document.createElement('h3');
    heading.className = 'inspector__section-heading';
    heading.textContent = 'Shaping';
    section.appendChild(heading);

    const table = document.createElement('table');
    table.className = 'inspector__table';

    // Scores
    if (shaping.scores) {
      const scoresRow = createTableRow('Scores', formatObject(shaping.scores));
      table.appendChild(scoresRow);
    }

    // Weights
    if (shaping.weights) {
      const weightsRow = createTableRow('Weights', formatObject(shaping.weights));
      table.appendChild(weightsRow);
    }

    // Intent
    const intentRow = createTableRow('Intent', String(shaping.intent ?? '—'));
    table.appendChild(intentRow);

    // Assumed default
    const assumedRow = createTableRow('Assumed Default', String(shaping.assumed_default ?? '—'));
    table.appendChild(assumedRow);

    // Iterations
    const iterRow = createTableRow('Iterations', String(shaping.iterations ?? '—'));
    table.appendChild(iterRow);

    // Degraded
    const degradedRow = createTableRow('Degraded', String(shaping.degraded ?? '—'));
    table.appendChild(degradedRow);

    section.appendChild(table);
    return section;
  }

  /**
   * Renders the advisories list.
   */
  function renderAdvisories(advisories) {
    const section = document.createElement('div');
    section.className = 'inspector__section';

    const heading = document.createElement('h3');
    heading.className = 'inspector__section-heading';
    heading.textContent = 'Advisories';
    section.appendChild(heading);

    if (!advisories || advisories.length === 0) {
      const empty = document.createElement('p');
      empty.className = 'inspector__empty-field';
      empty.textContent = 'None';
      section.appendChild(empty);
      return section;
    }

    const list = document.createElement('ul');
    list.className = 'inspector__advisories-list';

    for (const advisory of advisories) {
      const item = document.createElement('li');
      item.className = 'inspector__advisory-item';
      item.textContent = typeof advisory === 'string'
        ? advisory
        : `[${advisory.type || 'info'}] ${advisory.message || JSON.stringify(advisory)}`;
      list.appendChild(item);
    }

    section.appendChild(list);
    return section;
  }

  /**
   * Renders the flags section: weather_checked, thermal_checked, warmup_waypoint.
   */
  function renderFlags(contract) {
    const section = document.createElement('div');
    section.className = 'inspector__section';

    const heading = document.createElement('h3');
    heading.className = 'inspector__section-heading';
    heading.textContent = 'Flags';
    section.appendChild(heading);

    const table = document.createElement('table');
    table.className = 'inspector__table';

    table.appendChild(createTableRow('weather_checked', String(contract.weather_checked ?? '—')));
    table.appendChild(createTableRow('thermal_checked', String(contract.thermal_checked ?? '—')));
    table.appendChild(createTableRow(
      'warmup_waypoint',
      contract.warmup_waypoint
        ? JSON.stringify(contract.warmup_waypoint)
        : 'null'
    ));

    section.appendChild(table);
    return section;
  }

  /**
   * Renders the route on the map with via markers.
   * Uses the injectable createMapFn for testability.
   */
  function renderRouteOnMap(route) {
    clearMap();

    if (!route || !route.waypoints || route.waypoints.length === 0) {
      return;
    }

    if (createMapFn) {
      try {
        currentMapInstance = createMapFn(mapContainer, route);
      } catch (err) {
        renderMapError(err.message || 'Failed to render map');
      }
    } else {
      // Without a map factory, render waypoints as a text list (fallback for non-map environments)
      renderWaypointList(route.waypoints);
    }
  }

  /**
   * Renders a map error state (R4.3: map failure doesn't suppress inspector).
   */
  function renderMapError(message) {
    mapContainer.innerHTML = '';
    const errorEl = document.createElement('div');
    errorEl.className = 'inspector__map-error';
    errorEl.setAttribute('role', 'alert');
    errorEl.textContent = `Map error: ${message}`;
    mapContainer.appendChild(errorEl);
  }

  /**
   * Renders waypoints as a list (fallback when no map library is available).
   */
  function renderWaypointList(waypoints) {
    mapContainer.innerHTML = '';
    const list = document.createElement('ul');
    list.className = 'inspector__waypoint-list';

    for (const wp of waypoints) {
      const item = document.createElement('li');
      item.className = `inspector__waypoint inspector__waypoint--${wp.type || 'via'}`;
      item.setAttribute('data-waypoint-type', wp.type || 'via');
      item.textContent = `${wp.type || 'via'}: ${wp.lat}, ${wp.lng}${wp.name ? ` (${wp.name})` : ''}`;
      list.appendChild(item);
    }

    mapContainer.appendChild(list);
  }

  /**
   * Clears the map display.
   */
  function clearMap() {
    if (currentMapInstance && currentMapInstance.destroy) {
      currentMapInstance.destroy();
      currentMapInstance = null;
    }
    mapContainer.innerHTML = '';
  }

  /**
   * Returns the root element.
   */
  function getElement() {
    return root;
  }

  /**
   * Destroys the inspector and cleans up.
   */
  function destroy() {
    clearMap();
    root.remove();
  }

  return {
    setContract,
    setError,
    getElement,
    destroy,
  };
}

// --- Helpers ---

/**
 * Creates a table row with a label and value.
 */
function createTableRow(label, value) {
  const row = document.createElement('tr');

  const labelCell = document.createElement('td');
  labelCell.className = 'inspector__label';
  labelCell.textContent = label;

  const valueCell = document.createElement('td');
  valueCell.className = 'inspector__value';
  valueCell.textContent = value;

  row.appendChild(labelCell);
  row.appendChild(valueCell);
  return row;
}

/**
 * Formats an object as a compact key: value string for display.
 */
function formatObject(obj) {
  if (!obj || typeof obj !== 'object') return String(obj);
  return Object.entries(obj)
    .map(([k, v]) => `${k}: ${v}`)
    .join(', ');
}
