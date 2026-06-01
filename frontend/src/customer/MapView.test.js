/**
 * MapView unit tests
 *
 * Tests:
 * - Polyline decoding (HERE flexible polyline format)
 * - Error handling for invalid polylines
 * - Component mounting and empty state
 * - Route rendering from contract (no geometry recomputation)
 *
 * Validates: Requirements R1.2, R6.1, R6.2
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { encode } from '@here/flexpolyline';
import { decodePolyline } from './MapView.js';

describe('decodePolyline', () => {
  it('decodes a valid HERE flexible polyline into [lng, lat] coordinates', () => {
    // Encode a known polyline using the HERE library
    const inputCoords = [
      [52.5200, 13.4050],  // Berlin [lat, lng]
      [48.8566, 2.3522],   // Paris
      [51.5074, -0.1278],  // London
    ];

    const encoded = encode({ precision: 5, polyline: inputCoords });
    const result = decodePolyline(encoded);

    // Result should be in [lng, lat] order (GeoJSON)
    expect(result).toHaveLength(3);
    expect(result[0][0]).toBeCloseTo(13.4050, 4); // lng
    expect(result[0][1]).toBeCloseTo(52.5200, 4); // lat
    expect(result[1][0]).toBeCloseTo(2.3522, 4);
    expect(result[1][1]).toBeCloseTo(48.8566, 4);
    expect(result[2][0]).toBeCloseTo(-0.1278, 4);
    expect(result[2][1]).toBeCloseTo(51.5074, 4);
  });

  it('decodes a polyline with third dimension (altitude)', () => {
    const inputCoords = [
      [52.5200, 13.4050, 34],
      [48.8566, 2.3522, 67],
    ];

    const encoded = encode({ precision: 5, thirdDim: 2, thirdDimPrecision: 0, polyline: inputCoords });
    const result = decodePolyline(encoded);

    // Should still return [lng, lat] pairs (altitude is ignored for map rendering)
    expect(result).toHaveLength(2);
    expect(result[0][0]).toBeCloseTo(13.4050, 4);
    expect(result[0][1]).toBeCloseTo(52.5200, 4);
  });

  it('throws on null input', () => {
    expect(() => decodePolyline(null)).toThrow('Polyline must be a non-empty string');
  });

  it('throws on undefined input', () => {
    expect(() => decodePolyline(undefined)).toThrow('Polyline must be a non-empty string');
  });

  it('throws on empty string', () => {
    expect(() => decodePolyline('')).toThrow('Polyline must be a non-empty string');
  });

  it('throws on non-string input', () => {
    expect(() => decodePolyline(123)).toThrow('Polyline must be a non-empty string');
  });

  it('throws on invalid polyline data (not HERE format)', () => {
    // Google-style encoded polyline (different format)
    const googlePolyline = '_p~iF~ps|U_ulLnnqC_mqNvxq`@';
    expect(() => decodePolyline(googlePolyline)).toThrow();
  });

  it('throws on random garbage string', () => {
    expect(() => decodePolyline('!!!invalid!!!')).toThrow();
  });

  it('never recomputes geometry — output matches encoded input exactly', () => {
    // Property: the decoded coordinates must match the original input
    // (within floating point precision of the encoding)
    const inputCoords = [
      [40.7128, -74.0060],  // NYC
      [34.0522, -118.2437], // LA
    ];

    const encoded = encode({ precision: 5, polyline: inputCoords });
    const result = decodePolyline(encoded);

    // Verify we get back what was encoded (in [lng, lat] order)
    expect(result[0][0]).toBeCloseTo(-74.0060, 4);
    expect(result[0][1]).toBeCloseTo(40.7128, 4);
    expect(result[1][0]).toBeCloseTo(-118.2437, 4);
    expect(result[1][1]).toBeCloseTo(34.0522, 4);
  });
});

describe('createMapView', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    document.body.removeChild(container);
  });

  it('mounts into the container and shows empty state initially', async () => {
    // We need to mock maplibre-gl since jsdom doesn't support WebGL
    vi.mock('maplibre-gl', () => {
      const MockMap = vi.fn().mockImplementation(() => ({
        addControl: vi.fn(),
        addSource: vi.fn(),
        addLayer: vi.fn(),
        removeLayer: vi.fn(),
        removeSource: vi.fn(),
        getLayer: vi.fn().mockReturnValue(null),
        getSource: vi.fn().mockReturnValue(null),
        isStyleLoaded: vi.fn().mockReturnValue(true),
        fitBounds: vi.fn(),
        once: vi.fn(),
        remove: vi.fn(),
      }));

      const MockMarker = vi.fn().mockImplementation(() => ({
        setLngLat: vi.fn().mockReturnThis(),
        addTo: vi.fn().mockReturnThis(),
        remove: vi.fn(),
      }));

      const MockLngLatBounds = vi.fn().mockImplementation(() => ({
        extend: vi.fn().mockReturnThis(),
      }));

      return {
        default: {
          Map: MockMap,
          Marker: MockMarker,
          LngLatBounds: MockLngLatBounds,
          AttributionControl: vi.fn(),
        },
        Map: MockMap,
        Marker: MockMarker,
        LngLatBounds: MockLngLatBounds,
        AttributionControl: vi.fn(),
      };
    });

    // Dynamic import after mock
    const { createMapView } = await import('./MapView.js');
    const mapView = createMapView(container);

    // Should have the map-view wrapper
    const wrapper = container.querySelector('.map-view');
    expect(wrapper).not.toBeNull();

    // Empty state should be visible initially
    const emptyState = container.querySelector('.map-view__empty-state--visible');
    expect(emptyState).not.toBeNull();

    // Should have the empty state text
    const emptyText = container.querySelector('.map-view__empty-text');
    expect(emptyText.textContent).toBe('No route to display');
  });

  it('logs error and shows empty state when polyline cannot be decoded', async () => {
    vi.mock('maplibre-gl', () => {
      const MockMap = vi.fn().mockImplementation(() => ({
        addControl: vi.fn(),
        addSource: vi.fn(),
        addLayer: vi.fn(),
        removeLayer: vi.fn(),
        removeSource: vi.fn(),
        getLayer: vi.fn().mockReturnValue(null),
        getSource: vi.fn().mockReturnValue(null),
        isStyleLoaded: vi.fn().mockReturnValue(true),
        fitBounds: vi.fn(),
        once: vi.fn(),
        remove: vi.fn(),
      }));

      return {
        default: {
          Map: MockMap,
          Marker: vi.fn().mockImplementation(() => ({
            setLngLat: vi.fn().mockReturnThis(),
            addTo: vi.fn().mockReturnThis(),
            remove: vi.fn(),
          })),
          LngLatBounds: vi.fn().mockImplementation(() => ({
            extend: vi.fn().mockReturnThis(),
          })),
          AttributionControl: vi.fn(),
        },
        Map: MockMap,
        Marker: vi.fn().mockImplementation(() => ({
          setLngLat: vi.fn().mockReturnThis(),
          addTo: vi.fn().mockReturnThis(),
          remove: vi.fn(),
        })),
        LngLatBounds: vi.fn().mockImplementation(() => ({
          extend: vi.fn().mockReturnThis(),
        })),
        AttributionControl: vi.fn(),
      };
    });

    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    const { createMapView } = await import('./MapView.js');
    const mapView = createMapView(container);

    // Try to set an invalid polyline
    mapView.setRoute({
      polyline: 'totally-invalid-not-here-format!!!',
      waypoints: [],
      summary: { distance_m: 1000, duration_s: 60 },
    });

    // Should log the error
    expect(consoleSpy).toHaveBeenCalledWith(
      expect.stringContaining('[MapView] Failed to decode HERE flexible polyline format'),
      expect.objectContaining({ polyline: 'totally-invalid-not-here-format!!!' })
    );

    // Empty state should be visible
    const emptyState = container.querySelector('.map-view__empty-state--visible');
    expect(emptyState).not.toBeNull();

    consoleSpy.mockRestore();
  });
});
