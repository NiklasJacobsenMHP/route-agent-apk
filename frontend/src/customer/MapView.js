/**
 * MapView — Renders the route from the routing contract onto a map.
 *
 * Responsibilities:
 * - Decode polyline assuming HERE flexible polyline format
 * - Draw the route on the map
 * - Render origin/destination/via markers distinctly
 * - Fit viewport to route bounds with eased transition
 * - Render strictly from the contract; never recompute geometry
 * - On decode failure: discard payload, show empty state, log error
 *
 * Requirements: R1.2, R6.1, R6.2
 */

import { decode } from '@here/flexpolyline';
import { createMap, drawRoute, clearRoute, addMarker, fitBounds, getMapCenter } from './mapAdapter.js';
import './map-view.css';

/**
 * @typedef {Object} Waypoint
 * @property {'origin'|'destination'|'via'} type
 * @property {number} lat
 * @property {number} lng
 * @property {string} [name]
 */

/**
 * @typedef {Object} RouteContract
 * @property {string} polyline - HERE flexible polyline encoded string
 * @property {Waypoint[]} waypoints - Origin, via, and destination waypoints
 * @property {{ distance_m: number, duration_s: number }} summary
 */

/**
 * @typedef {Object} MapViewInstance
 * @property {function(RouteContract): void} setRoute - Render a route from contract
 * @property {function(): void} clear - Clear the current route
 * @property {function(): void} destroy - Cleanup
 */

/**
 * Decodes a HERE flexible polyline string into an array of [lng, lat] coordinates
 * suitable for GeoJSON/MapLibre (which expects [lng, lat] order).
 *
 * @param {string} encoded - HERE flexible polyline encoded string
 * @returns {Array<[number, number]>} Array of [lng, lat] pairs
 * @throws {Error} If the polyline cannot be decoded
 */
function decodePolyline(encoded) {
  if (!encoded || typeof encoded !== 'string') {
    throw new Error('Polyline must be a non-empty string');
  }

  const result = decode(encoded);

  if (!result || !Array.isArray(result.polyline) || result.polyline.length === 0) {
    throw new Error('Decoded polyline contains no coordinates');
  }

  // HERE flexpolyline returns [lat, lng, ...] — convert to [lng, lat] for GeoJSON
  return result.polyline.map(([lat, lng]) => [lng, lat]);
}

/**
 * Creates and mounts the MapView into the given container.
 *
 * @param {HTMLElement} container - The DOM element to mount into
 * @returns {MapViewInstance}
 */
export function createMapView(container) {
  // Create the map container element
  const wrapper = document.createElement('div');
  wrapper.className = 'map-view';

  const mapContainer = document.createElement('div');
  mapContainer.className = 'map-view__canvas';
  wrapper.appendChild(mapContainer);

  // Empty state overlay (hidden by default)
  const emptyState = document.createElement('div');
  emptyState.className = 'map-view__empty-state';
  emptyState.setAttribute('role', 'status');
  emptyState.setAttribute('aria-live', 'polite');
  emptyState.innerHTML = `
    <div class="map-view__empty-icon" aria-hidden="true">
      <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
        <path d="M24 4C16.268 4 10 10.268 10 18c0 10.5 14 26 14 26s14-15.5 14-26c0-7.732-6.268-14-14-14z" stroke="currentColor" stroke-width="2" fill="none"/>
        <circle cx="24" cy="18" r="5" stroke="currentColor" stroke-width="2" fill="none"/>
      </svg>
    </div>
    <p class="map-view__empty-text">No route to display</p>
    <p class="map-view__empty-hint">Enter a destination to see your route</p>
  `;
  wrapper.appendChild(emptyState);

  container.innerHTML = '';
  container.appendChild(wrapper);

  // Initialize the map
  const { map, destroy: destroyMap } = createMap(mapContainer);

  // MapLibre may initialize before the container has computed dimensions
  // (e.g. inside a CSS grid that hasn't laid out yet). Force a resize once
  // the browser has painted the layout.
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      map.resize();
    });
  });

  // Keep the map sized correctly if the container is resized later.
  // Guard for environments without ResizeObserver (older browsers, jsdom).
  const resizeObserver = typeof ResizeObserver !== 'undefined'
    ? new ResizeObserver(() => { map.resize(); })
    : null;
  if (resizeObserver) resizeObserver.observe(mapContainer);

  // Track current markers for cleanup
  let currentMarkers = [];
  let hasRoute = false;

  /**
   * Shows the empty state overlay.
   */
  function showEmptyState() {
    emptyState.classList.add('map-view__empty-state--visible');
    hasRoute = false;
  }

  /**
   * Hides the empty state overlay.
   */
  function hideEmptyState() {
    emptyState.classList.remove('map-view__empty-state--visible');
  }

  /**
   * Removes all current markers from the map.
   */
  function clearMarkers() {
    for (const m of currentMarkers) {
      m.remove();
    }
    currentMarkers = [];
  }

  /**
   * Renders a route from the routing contract.
   * Decodes the polyline assuming HERE flexible polyline format.
   * If decoding fails, discards the payload and shows empty state.
   *
   * @param {RouteContract} contract
   */
  function setRoute(contract) {
    if (!contract || !contract.polyline) {
      showEmptyState();
      return;
    }

    let coordinates;
    try {
      coordinates = decodePolyline(contract.polyline);
    } catch (err) {
      // Log the format error for developer inspection
      console.error(
        '[MapView] Failed to decode HERE flexible polyline format. Payload discarded.',
        { polyline: contract.polyline, error: err.message }
      );
      // Discard the payload and show empty state (R6.3)
      clear();
      showEmptyState();
      return;
    }

    // Hide empty state
    hideEmptyState();
    hasRoute = true;

    // Wait for map to be ready before drawing
    if (map.isStyleLoaded()) {
      renderRoute(coordinates, contract.waypoints);
    } else {
      map.once('load', () => {
        renderRoute(coordinates, contract.waypoints);
      });
    }
  }

  /**
   * Internal: draws the route and markers once the map style is loaded.
   */
  function renderRoute(coordinates, waypoints) {
    // Clear previous route and markers
    clearRoute(map);
    clearMarkers();

    // Draw the route polyline (indigo accent on a soft dark casing)
    drawRoute(map, coordinates, {
      color: '#4f46e5',
      width: 5,
    });

    // Render waypoint markers distinctly
    if (Array.isArray(waypoints)) {
      for (const wp of waypoints) {
        if (wp && typeof wp.lat === 'number' && typeof wp.lng === 'number') {
          const markerType = wp.type || 'via';
          const markerInstance = addMarker(map, {
            lngLat: [wp.lng, wp.lat],
            type: markerType,
            label: wp.name || markerType,
            pulse: markerType === 'origin', // Subtle pulse on origin position indicator
          });
          currentMarkers.push(markerInstance);
        }
      }
    }

    // Fit viewport to route bounds with eased transition
    fitBounds(map, coordinates, {
      padding: 60,
      duration: 1000,
    });
  }

  /**
   * Clears the current route and markers.
   */
  function clear() {
    if (map.isStyleLoaded()) {
      clearRoute(map);
    }
    clearMarkers();
    hasRoute = false;
  }

  /**
   * Destroys the MapView and cleans up resources.
   */
  function destroy() {
    if (resizeObserver) resizeObserver.disconnect();
    clearMarkers();
    destroyMap();
  }

  // Show empty state initially
  showEmptyState();

  return {
    setRoute,
    clear,
    /**
     * Current map viewport center as {lat, lng}, or null. Used for autocomplete bias.
     * @returns {{lat: number, lng: number} | null}
     */
    getCenter() {
      return getMapCenter(map);
    },
    destroy,
  };
}

// Export decodePolyline for testing
export { decodePolyline };
