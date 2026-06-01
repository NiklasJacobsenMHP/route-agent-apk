/**
 * Thin map-library adapter wrapping MapLibre GL JS.
 * Keeps the MapView component API stable regardless of the underlying map library.
 * All MapLibre-specific calls are isolated here.
 */

import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

/**
 * @typedef {Object} MapInstance
 * @property {maplibregl.Map} map - The underlying MapLibre map instance
 * @property {function} destroy - Cleanup function
 */

/**
 * Creates a map instance in the given container.
 * Uses a free tile source (OpenFreeMap / demotiles) so no API key is needed.
 *
 * @param {HTMLElement} container - DOM element to mount the map into
 * @returns {MapInstance}
 */
export function createMap(container) {
  const map = new maplibregl.Map({
    container,
    style: {
      version: 8,
      sources: {
        'osm-tiles': {
          type: 'raster',
          tiles: [
            'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          ],
          tileSize: 256,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        },
      },
      layers: [
        {
          id: 'osm-tiles-layer',
          type: 'raster',
          source: 'osm-tiles',
          minzoom: 0,
          maxzoom: 19,
        },
      ],
    },
    center: [10.0, 51.0], // Default center (Europe)
    zoom: 5,
    attributionControl: false,
  });

  // Add compact attribution
  map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');

  return {
    map,
    destroy() {
      map.remove();
    },
  };
}

/**
 * Returns the current map viewport center as {lat, lng}, or null if unavailable.
 * Used to bias place autocomplete toward locally relevant results.
 *
 * @param {maplibregl.Map} map
 * @returns {{lat: number, lng: number} | null}
 */
export function getMapCenter(map) {
  try {
    const c = map.getCenter();
    if (c && typeof c.lat === 'number' && typeof c.lng === 'number') {
      return { lat: c.lat, lng: c.lng };
    }
  } catch {
    // Map not ready / destroyed
  }
  return null;
}

/**
 * Checks if the user prefers reduced motion.
 * @returns {boolean}
 */
export function prefersReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** @type {number|null} */
let _routeDrawAnimationId = null;

/**
 * Draws a route polyline on the map with an eased stroke-reveal animation.
 * The route appears progressively as if being drawn, using line-dasharray.
 * Respects prefers-reduced-motion by showing the route instantly.
 *
 * @param {maplibregl.Map} map
 * @param {Array<[number, number]>} coordinates - Array of [lng, lat] pairs (GeoJSON order)
 * @param {Object} [options]
 * @param {string} [options.color] - Line color
 * @param {number} [options.width] - Line width
 * @param {boolean} [options.animate] - Whether to animate the draw (default: true)
 */
export function drawRoute(map, coordinates, options = {}) {
  const { color = '#4f46e5', width = 5, animate = true } = options;

  // Cancel any in-progress draw animation
  if (_routeDrawAnimationId !== null) {
    cancelAnimationFrame(_routeDrawAnimationId);
    _routeDrawAnimationId = null;
  }

  // Remove existing route if present
  if (map.getLayer('route-line')) {
    map.removeLayer('route-line');
  }
  if (map.getLayer('route-line-casing')) {
    map.removeLayer('route-line-casing');
  }
  if (map.getSource('route')) {
    map.removeSource('route');
  }

  map.addSource('route', {
    type: 'geojson',
    data: {
      type: 'Feature',
      geometry: {
        type: 'LineString',
        coordinates,
      },
    },
  });

  // Casing — a soft translucent dark halo that lifts the line off the light map
  // tiles (a white casing washed out against the pale basemap).
  map.addLayer({
    id: 'route-line-casing',
    type: 'line',
    source: 'route',
    layout: {
      'line-join': 'round',
      'line-cap': 'round',
    },
    paint: {
      'line-color': '#1b1830',
      'line-width': width + 4,
      'line-opacity': 0.22,
    },
  });

  // Main route line
  map.addLayer({
    id: 'route-line',
    type: 'line',
    source: 'route',
    layout: {
      'line-join': 'round',
      'line-cap': 'round',
    },
    paint: {
      'line-color': color,
      'line-width': width,
      'line-dasharray': [0, 1], // Start fully hidden for animation
    },
  });

  // Animate the route draw reveal (eased stroke reveal)
  if (animate && !prefersReducedMotion()) {
    animateRouteDraw(map);
  } else {
    // Show route instantly (no animation or reduced motion)
    map.setPaintProperty('route-line', 'line-dasharray', [1, 0]);
  }
}

/**
 * Animates the route line appearing progressively using line-dasharray.
 * Uses an ease-out cubic curve for a natural reveal feel.
 * Duration: ~800ms — fast enough to never delay interaction.
 *
 * @param {maplibregl.Map} map
 */
function animateRouteDraw(map) {
  const duration = 800; // ms — snappy, never delays interaction
  const startTime = performance.now();

  function step(now) {
    const elapsed = now - startTime;
    const rawProgress = Math.min(elapsed / duration, 1);
    // Ease-out cubic: fast start, gentle finish
    const progress = 1 - Math.pow(1 - rawProgress, 3);

    // line-dasharray: [drawn, gap] — as progress goes 0→1, drawn fills the line
    // Using a large total (2) so the gap disappears smoothly
    const drawn = progress * 2;
    const gap = 2 - drawn;

    try {
      if (map.getLayer('route-line')) {
        map.setPaintProperty('route-line', 'line-dasharray', [drawn, gap]);
      }
    } catch {
      // Map may have been destroyed during animation — bail silently
      _routeDrawAnimationId = null;
      return;
    }

    if (rawProgress < 1) {
      _routeDrawAnimationId = requestAnimationFrame(step);
    } else {
      // Ensure final state is fully drawn (no dash)
      try {
        if (map.getLayer('route-line')) {
          map.setPaintProperty('route-line', 'line-dasharray', [1, 0]);
        }
      } catch {
        // Ignore if map destroyed
      }
      _routeDrawAnimationId = null;
    }
  }

  _routeDrawAnimationId = requestAnimationFrame(step);
}

/**
 * Clears the route from the map.
 * @param {maplibregl.Map} map
 */
export function clearRoute(map) {
  if (map.getLayer('route-line')) {
    map.removeLayer('route-line');
  }
  if (map.getLayer('route-line-casing')) {
    map.removeLayer('route-line-casing');
  }
  if (map.getSource('route')) {
    map.removeSource('route');
  }
}

/**
 * @typedef {Object} MarkerInstance
 * @property {maplibregl.Marker} marker
 * @property {function} remove
 */

/**
 * Adds a marker to the map.
 * When type is 'origin' and pulse is true, applies the position-pulse animation class.
 *
 * @param {maplibregl.Map} map
 * @param {Object} options
 * @param {[number, number]} options.lngLat - [lng, lat]
 * @param {'origin'|'destination'|'via'} options.type - Marker type for distinct styling
 * @param {string} [options.label] - Optional label
 * @param {boolean} [options.pulse] - Whether to apply the pulse animation (origin only)
 * @returns {MarkerInstance}
 */
export function addMarker(map, { lngLat, type, label, pulse = false }) {
  const el = document.createElement('div');
  el.className = `map-marker map-marker--${type}`;
  if (pulse && type === 'origin') {
    el.classList.add('map-marker--position');
  }
  el.setAttribute('aria-label', label || type);

  // Inner dot
  const dot = document.createElement('div');
  dot.className = 'map-marker__dot';
  el.appendChild(dot);

  const marker = new maplibregl.Marker({ element: el })
    .setLngLat(lngLat)
    .addTo(map);

  return {
    marker,
    remove() {
      marker.remove();
    },
  };
}

/**
 * Fits the map viewport to the given bounds with padding and eased transition.
 * Respects prefers-reduced-motion by snapping instantly.
 *
 * @param {maplibregl.Map} map
 * @param {Array<[number, number]>} coordinates - Array of [lng, lat] pairs
 * @param {Object} [options]
 * @param {number} [options.padding] - Padding in pixels
 * @param {number} [options.duration] - Animation duration in ms
 */
export function fitBounds(map, coordinates, options = {}) {
  const { padding = 60, duration = 1000 } = options;

  if (!coordinates || coordinates.length === 0) return;

  const bounds = new maplibregl.LngLatBounds();
  for (const coord of coordinates) {
    bounds.extend(coord);
  }

  // Respect prefers-reduced-motion: snap instantly instead of easing
  const animDuration = prefersReducedMotion() ? 0 : duration;

  map.fitBounds(bounds, {
    padding,
    duration: animDuration,
    easing: (t) => 1 - Math.pow(1 - t, 3), // ease-out cubic
  });
}
