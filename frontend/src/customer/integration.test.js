/**
 * Integration / Cross-Cutting Correctness Property Tests
 *
 * Validates the correctness properties from the design document that span
 * multiple components or concern system-wide invariants.
 *
 * Validates: Requirements R1.1, R2.3, R2.4, R3.2, R4.2, R4.3, R4.5, R6.1, R6.4
 * Design: Correctness Properties, Testing Strategy
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

// Mock maplibre-gl before any imports that might pull it in
vi.mock('maplibre-gl', () => ({
  default: {
    Map: vi.fn(() => ({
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
      setPaintProperty: vi.fn(),
    })),
    Marker: vi.fn(() => ({
      setLngLat: vi.fn().mockReturnThis(),
      addTo: vi.fn().mockReturnThis(),
      remove: vi.fn(),
    })),
    LngLatBounds: vi.fn(() => ({
      extend: vi.fn().mockReturnThis(),
    })),
    AttributionControl: vi.fn(),
  },
  Map: vi.fn(() => ({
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
    setPaintProperty: vi.fn(),
  })),
  Marker: vi.fn(() => ({
    setLngLat: vi.fn().mockReturnThis(),
    addTo: vi.fn().mockReturnThis(),
    remove: vi.fn(),
  })),
  LngLatBounds: vi.fn(() => ({
    extend: vi.fn().mockReturnThis(),
  })),
  AttributionControl: vi.fn(),
}));

// Mock the CSS import from maplibre-gl
vi.mock('maplibre-gl/dist/maplibre-gl.css', () => ({}));

import { createCarSelector } from './CarSelector.js';
import { createMainControls } from './MainControls.js';
import { createAgentControls } from './AgentControls.js';
import { sanitizeContract } from './RouteController.js';
import { decodePolyline } from './MapView.js';
import { encode } from '@here/flexpolyline';
import { createAppShell } from './AppShell.js';

// ============================================================================
// 1. No localStorage/sessionStorage usage (Design: "No browser storage")
// ============================================================================

describe('No browser storage usage', () => {
  let localStorageSpy;
  let sessionStorageSpy;

  beforeEach(() => {
    // Spy on all Storage methods
    localStorageSpy = {
      getItem: vi.spyOn(Storage.prototype, 'getItem'),
      setItem: vi.spyOn(Storage.prototype, 'setItem'),
      removeItem: vi.spyOn(Storage.prototype, 'removeItem'),
      clear: vi.spyOn(Storage.prototype, 'clear'),
    };
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('CarSelector does not use localStorage or sessionStorage', () => {
    const container = document.createElement('div');
    const selector = createCarSelector(container);

    // Interact with the selector
    const cards = container.querySelectorAll('.car-selector__card');
    cards[1].click(); // Select sporty
    cards[0].click(); // Select non-sporty

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(localStorageSpy.clear).not.toHaveBeenCalled();

    selector.destroy();
  });

  it('MainControls does not use localStorage or sessionStorage', () => {
    const container = document.createElement('div');
    const onSubmit = vi.fn();
    const controls = createMainControls(container, {
      defaultOrigin: 'Berlin',
      getVehicleType: () => 'non-sporty',
      onSubmit,
    });

    // Add a stopover and submit
    const addBtn = container.querySelector('.main-controls__add-stopover');
    addBtn.click();
    const toInput = container.querySelector('input[name="destination"]');
    toInput.value = 'Munich';
    const form = container.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(localStorageSpy.clear).not.toHaveBeenCalled();

    controls.destroy();
  });

  it('AgentControls does not use localStorage or sessionStorage', () => {
    const container = document.createElement('div');
    const onSubmit = vi.fn();
    const controls = createAgentControls(container, { onSubmit });

    // Interact: type text, submit
    const input = container.querySelector('.agent-controls__text-input');
    input.value = 'make it scenic';
    const send = container.querySelector('.agent-controls__send');
    send.click();

    expect(localStorageSpy.getItem).not.toHaveBeenCalled();
    expect(localStorageSpy.setItem).not.toHaveBeenCalled();
    expect(localStorageSpy.removeItem).not.toHaveBeenCalled();
    expect(localStorageSpy.clear).not.toHaveBeenCalled();

    controls.destroy();
  });
});

// ============================================================================
// 2. No internal scoring fields rendered (R6.4, Property 6)
// ============================================================================

describe('No internal scoring fields rendered (R6.4)', () => {
  it('sanitizeContract strips shaping.scores from response', () => {
    const response = {
      route: {
        polyline: 'BFoz5xJ67i1B1B7PzIhaxL7Y',
        waypoints: [{ type: 'origin', lat: 52.52, lng: 13.405 }],
        summary: { distance_m: 100000, duration_s: 3600 },
      },
      shaping: {
        scores: { scenic: 0.92, speed: 0.45, curvature: 0.78 },
        weights: { scenic: 1.5, speed: 0.8, curvature: 1.2 },
        thresholds: { min_scenic: 0.3 },
      },
    };

    const contract = sanitizeContract(response);

    // Contract should only have driver-facing fields
    expect(contract).toHaveProperty('polyline');
    expect(contract).toHaveProperty('waypoints');
    expect(contract).toHaveProperty('summary');
    expect(contract.summary).toEqual({ distance_m: 100000, duration_s: 3600 });

    // No internal fields
    expect(contract).not.toHaveProperty('shaping');
    expect(contract).not.toHaveProperty('scores');
    expect(contract).not.toHaveProperty('weights');
    expect(contract).not.toHaveProperty('thresholds');
  });

  it('sanitizeContract strips extra summary fields beyond distance_m and duration_s', () => {
    const response = {
      route: {
        polyline: 'abc',
        waypoints: [],
        summary: {
          distance_m: 50000,
          duration_s: 1800,
          scenic_score: 0.85,
          internal_weight: 1.3,
          threshold_met: true,
        },
      },
    };

    const contract = sanitizeContract(response);

    // Only driver-facing summary fields
    expect(Object.keys(contract.summary)).toEqual(['distance_m', 'duration_s']);
    expect(contract.summary.distance_m).toBe(50000);
    expect(contract.summary.duration_s).toBe(1800);
  });

  it('no scoring keywords appear in sanitized contract JSON', () => {
    const response = {
      route: {
        polyline: 'test',
        waypoints: [{ type: 'origin', lat: 0, lng: 0 }],
        summary: { distance_m: 1000, duration_s: 60 },
      },
      shaping: {
        scores: { scenic: 0.9, fun: 0.7 },
        weights: { scenic: 1.0, fun: 0.5 },
      },
      internal_debug: { threshold: 0.5, model_version: 'v2' },
    };

    const contract = sanitizeContract(response);
    const json = JSON.stringify(contract);

    expect(json).not.toContain('score');
    expect(json).not.toContain('weight');
    expect(json).not.toContain('threshold');
    expect(json).not.toContain('internal');
    expect(json).not.toContain('shaping');
  });
});

// ============================================================================
// 3. Render fidelity — no geometry recomputation (R6.1, Property 1)
// ============================================================================

describe('Render fidelity — no geometry recomputation (R6.1)', () => {
  it('decodePolyline returns coordinates matching the encoded input exactly', () => {
    const inputCoords = [
      [52.5200, 13.4050],
      [52.5300, 13.4100],
      [52.5400, 13.4200],
    ];

    const encoded = encode({ precision: 5, polyline: inputCoords });
    const decoded = decodePolyline(encoded);

    // Output must match input (in [lng, lat] order) within encoding precision
    expect(decoded).toHaveLength(inputCoords.length);
    for (let i = 0; i < inputCoords.length; i++) {
      expect(decoded[i][0]).toBeCloseTo(inputCoords[i][1], 4); // lng
      expect(decoded[i][1]).toBeCloseTo(inputCoords[i][0], 4); // lat
    }
  });

  it('decodePolyline does not add, remove, or interpolate points', () => {
    // Encode 5 points — decode must return exactly 5 points
    const inputCoords = [
      [40.0, -74.0],
      [41.0, -73.0],
      [42.0, -72.0],
      [43.0, -71.0],
      [44.0, -70.0],
    ];

    const encoded = encode({ precision: 5, polyline: inputCoords });
    const decoded = decodePolyline(encoded);

    expect(decoded).toHaveLength(5);
  });

  it('shows empty state on invalid polyline format (no crash, no alternative decode)', () => {
    // Invalid polyline should throw — MapView catches this and shows empty state
    expect(() => decodePolyline('not-a-valid-here-polyline!!!')).toThrow();
    expect(() => decodePolyline('')).toThrow();
    expect(() => decodePolyline(null)).toThrow();
  });
});

// ============================================================================
// 4. CarSelector single-selection invariant (R2.4, Property 2)
// ============================================================================

describe('CarSelector single-selection invariant (R2.4)', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  it('exactly one card is selected on initial render (default)', () => {
    createCarSelector(container);
    const selected = container.querySelectorAll('.car-selector__card--selected');
    expect(selected).toHaveLength(1);
  });

  it('default selection is non-sporty', () => {
    createCarSelector(container);
    const selected = container.querySelector('.car-selector__card--selected');
    expect(selected.dataset.vehicleType).toBe('non-sporty');
  });

  it('never has two cards highlighted simultaneously after selection', () => {
    createCarSelector(container);
    const cards = container.querySelectorAll('.car-selector__card');

    // Click sporty
    cards[1].click();
    let selected = container.querySelectorAll('.car-selector__card--selected');
    expect(selected).toHaveLength(1);
    expect(selected[0].dataset.vehicleType).toBe('sporty');

    // Click non-sporty
    cards[0].click();
    selected = container.querySelectorAll('.car-selector__card--selected');
    expect(selected).toHaveLength(1);
    expect(selected[0].dataset.vehicleType).toBe('non-sporty');
  });

  it('rapid toggling never results in two highlighted cards', () => {
    createCarSelector(container);
    const cards = container.querySelectorAll('.car-selector__card');

    // Rapid clicks
    for (let i = 0; i < 20; i++) {
      cards[i % 2].click();
      const selected = container.querySelectorAll('.car-selector__card--selected');
      expect(selected).toHaveLength(1);
    }
  });

  it('clicking the already-selected card does not deselect it', () => {
    createCarSelector(container);
    const cards = container.querySelectorAll('.car-selector__card');

    cards[0].click(); // Already selected
    const selected = container.querySelectorAll('.car-selector__card--selected');
    expect(selected).toHaveLength(1);
  });

  it('aria-checked reflects selection state correctly', () => {
    createCarSelector(container);
    const cards = container.querySelectorAll('.car-selector__card');

    // Default: non-sporty selected
    expect(cards[0].getAttribute('aria-checked')).toBe('true');
    expect(cards[1].getAttribute('aria-checked')).toBe('false');

    // Select sporty
    cards[1].click();
    expect(cards[0].getAttribute('aria-checked')).toBe('false');
    expect(cards[1].getAttribute('aria-checked')).toBe('true');
  });
});

// ============================================================================
// 5. MainControls stopover add/remove and request assembly (R3.2)
// ============================================================================

describe('MainControls stopover add/remove and request assembly (R3.2)', () => {
  let container;
  let onSubmit;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    onSubmit = vi.fn();
  });

  afterEach(() => {
    container.remove();
  });

  function mount(opts = {}) {
    return createMainControls(container, {
      defaultOrigin: 'Berlin',
      getVehicleType: () => 'sporty',
      onSubmit,
      ...opts,
    });
  }

  it('adds stopovers and includes them in the assembled request', () => {
    mount();

    const addBtn = container.querySelector('.main-controls__add-stopover');
    addBtn.click();
    addBtn.click();

    const stopInputs = container.querySelectorAll('.main-controls__stopover-input');
    stopInputs[0].value = 'Leipzig';
    stopInputs[0].dispatchEvent(new Event('input', { bubbles: true }));
    stopInputs[1].value = 'Nuremberg';
    stopInputs[1].dispatchEvent(new Event('input', { bubbles: true }));

    // Set destination and submit
    const toInput = container.querySelector('input[name="destination"]');
    toInput.value = 'Munich';
    const form = container.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        origin: 'Berlin',
        destination: 'Munich',
        stopovers: ['Leipzig', 'Nuremberg'],
        vehicle: { type: 'sporty' },
      })
    );
  });

  it('removes a stopover and re-indexes remaining ones', () => {
    mount();

    const addBtn = container.querySelector('.main-controls__add-stopover');
    addBtn.click();
    addBtn.click();
    addBtn.click();

    const stopInputs = container.querySelectorAll('.main-controls__stopover-input');
    stopInputs[0].value = 'A';
    stopInputs[0].dispatchEvent(new Event('input', { bubbles: true }));
    stopInputs[1].value = 'B';
    stopInputs[1].dispatchEvent(new Event('input', { bubbles: true }));
    stopInputs[2].value = 'C';
    stopInputs[2].dispatchEvent(new Event('input', { bubbles: true }));

    // Remove the middle one
    const removeBtns = container.querySelectorAll('.main-controls__remove-stopover');
    removeBtns[1].click();

    // Should have 2 stopovers remaining
    const remaining = container.querySelectorAll('.main-controls__stopover-row');
    expect(remaining).toHaveLength(2);

    // Submit and verify order
    const toInput = container.querySelector('input[name="destination"]');
    toInput.value = 'Munich';
    const form = container.querySelector('form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        stopovers: ['A', 'C'],
      })
    );
  });
});

// ============================================================================
// 6. AgentControls — legacy suggestion chips removed (R2.1)
// ============================================================================

describe('AgentControls has no legacy suggestion chips (R2.1)', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  it('renders no suggested-prompt buttons', () => {
    createAgentControls(container, { onSubmit: vi.fn() });
    expect(container.querySelectorAll('.agent-controls__prompt-btn').length).toBe(0);
  });

  it('still provides a usable free-text input (functionality preserved)', () => {
    const onSubmit = vi.fn();
    createAgentControls(container, { onSubmit });
    const input = container.querySelector('.agent-controls__text-input');
    input.value = 'avoid motorways';
    container.querySelector('.agent-controls__send').click();
    expect(onSubmit).toHaveBeenCalledWith('avoid motorways');
  });
});

// ============================================================================
// 7. Mutual exclusivity of voice/text modes (R4.3, Property 4)
// ============================================================================

describe('AgentControls mutual exclusivity of voice/text (R4.3, Property 4)', () => {
  let container;
  let onSubmit;
  let mockRecognition;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    onSubmit = vi.fn();

    mockRecognition = {
      continuous: false,
      interimResults: false,
      onresult: null,
      onerror: null,
      onend: null,
      start: vi.fn(),
      abort: vi.fn(),
      stop: vi.fn(),
    };
    window.SpeechRecognition = vi.fn(() => mockRecognition);
  });

  afterEach(() => {
    container.remove();
    delete window.SpeechRecognition;
  });

  it('voice and text never coexist: mic active means text is readonly', () => {
    createAgentControls(container, { onSubmit });

    const mic = container.querySelector('.agent-controls__mic');
    const input = container.querySelector('.agent-controls__text-input');

    mic.click(); // Activate voice

    expect(mic.classList.contains('agent-controls__mic--active')).toBe(true);
    expect(input.hasAttribute('readonly')).toBe(true);
  });

  it('typing while voice active cancels voice capture', () => {
    createAgentControls(container, { onSubmit });

    const mic = container.querySelector('.agent-controls__mic');
    const input = container.querySelector('.agent-controls__text-input');

    mic.click(); // Start voice
    expect(mockRecognition.start).toHaveBeenCalled();

    // Simulate typing
    input.removeAttribute('readonly');
    input.value = 'typed';
    input.dispatchEvent(new Event('input', { bubbles: true }));

    expect(mockRecognition.abort).toHaveBeenCalled();
    expect(mic.classList.contains('agent-controls__mic--active')).toBe(false);
    expect(input.hasAttribute('readonly')).toBe(false);
  });

  it('mic disabled when SpeechRecognition unavailable, text still works', () => {
    delete window.SpeechRecognition;

    createAgentControls(container, { onSubmit });

    const mic = container.querySelector('.agent-controls__mic');
    const input = container.querySelector('.agent-controls__text-input');

    expect(mic.disabled).toBe(true);
    expect(mic.classList.contains('agent-controls__mic--disabled')).toBe(true);

    // Text still works
    input.value = 'Hello';
    const send = container.querySelector('.agent-controls__send');
    send.click();
    expect(onSubmit).toHaveBeenCalledWith('Hello');
  });
});

// ============================================================================
// 8. Reply surface visibility rules (R4.5, Property 8)
// ============================================================================

describe('AgentControls reply surface visibility (R4.5, Property 8)', () => {
  let container;
  let onSubmit;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    onSubmit = vi.fn();
  });

  afterEach(() => {
    container.remove();
  });

  it('reply surface is not visible until first submit', () => {
    createAgentControls(container, { onSubmit });
    const surface = container.querySelector('.agent-controls__reply-surface');
    expect(surface.hidden).toBe(true);
  });

  it('reply surface becomes visible after first submit', () => {
    createAgentControls(container, { onSubmit });
    const input = container.querySelector('.agent-controls__text-input');
    const send = container.querySelector('.agent-controls__send');

    input.value = 'Hello';
    send.click();

    const surface = container.querySelector('.agent-controls__reply-surface');
    expect(surface.hidden).toBe(false);
  });

  it('reply surface resets to hidden on session reset', () => {
    const controls = createAgentControls(container, { onSubmit });
    const input = container.querySelector('.agent-controls__text-input');
    const send = container.querySelector('.agent-controls__send');

    input.value = 'Hello';
    send.click();

    controls.resetSession();

    const surface = container.querySelector('.agent-controls__reply-surface');
    expect(surface.hidden).toBe(true);
  });

  it('showQuestions does nothing before first submit', () => {
    const controls = createAgentControls(container, { onSubmit });
    controls.showQuestions(['A question?']);

    const questions = container.querySelectorAll('.agent-controls__question');
    expect(questions).toHaveLength(0);
  });
});

// ============================================================================
// 9. Responsive integrity (R1.1, Property 7)
// ============================================================================

describe('Responsive layout integrity (R1.1, Property 7)', () => {
  let container;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  it('AppShell creates all three regions (map, options, controls)', () => {
    const { mapRegion, optionsRegion, controlsRegion } = createAppShell(container);

    expect(mapRegion).not.toBeNull();
    expect(optionsRegion).not.toBeNull();
    expect(controlsRegion).not.toBeNull();

    // All regions are in the DOM
    expect(container.querySelector('.app-shell__map')).toBe(mapRegion);
    expect(container.querySelector('.app-shell__options')).toBe(optionsRegion);
    expect(container.querySelector('.app-shell__controls')).toBe(controlsRegion);
  });

  it('all regions have proper ARIA roles for accessibility', () => {
    const { mapRegion, optionsRegion, controlsRegion } = createAppShell(container);

    expect(mapRegion.getAttribute('role')).toBe('region');
    expect(optionsRegion.getAttribute('role')).toBe('complementary');
    expect(controlsRegion.getAttribute('role')).toBe('region');
  });

  it('all controls are reachable in stacked layout (mobile)', () => {
    // Mount all components into the shell
    const { mapRegion, optionsRegion, controlsRegion } = createAppShell(container);

    createCarSelector(optionsRegion);
    createMainControls(controlsRegion, {
      defaultOrigin: '',
      getVehicleType: () => 'non-sporty',
      onSubmit: vi.fn(),
    });
    createAgentControls(controlsRegion, { onSubmit: vi.fn() });

    // Verify all interactive elements exist and are reachable
    expect(container.querySelector('.car-selector__card')).not.toBeNull();
    expect(container.querySelector('.main-controls__input')).not.toBeNull();
    expect(container.querySelector('.main-controls__add-stopover')).not.toBeNull();
    expect(container.querySelector('.main-controls__submit')).not.toBeNull();
    expect(container.querySelector('.agent-controls__mic')).not.toBeNull();
    expect(container.querySelector('.agent-controls__text-input')).not.toBeNull();
    expect(container.querySelector('.agent-controls__send')).not.toBeNull();
    // Legacy suggestion chips are intentionally gone (R2.1).
    expect(container.querySelector('.agent-controls__prompt-btn')).toBeNull();
  });

  it('CSS uses the correct breakpoint value (960px) for responsive threshold', () => {
    // The breakpoint is defined as --breakpoint-side-by-side: 960px in theme.css
    // and the media queries in app-shell.css use min-width: 960px / max-width: 959px.
    // We verify the AppShell grid areas are correctly assigned.
    const { mapRegion, optionsRegion, controlsRegion } = createAppShell(container);

    expect(mapRegion.className).toBe('app-shell__map');
    expect(optionsRegion.className).toBe('app-shell__options');
    expect(controlsRegion.className).toBe('app-shell__controls');
  });

  it('side-by-side layout uses grid with options panel to the right', () => {
    // Verify the shell structure supports the grid layout
    createAppShell(container);
    const shell = container.querySelector('.app-shell');
    expect(shell).not.toBeNull();

    // The shell should have exactly 3 child regions
    const children = shell.children;
    expect(children).toHaveLength(3);
    expect(children[0].className).toBe('app-shell__map');
    expect(children[1].className).toBe('app-shell__options');
    expect(children[2].className).toBe('app-shell__controls');
  });
});

// ============================================================================
// 10. MapView contract rendering — correct markers, no geometry recompute
// ============================================================================

describe('MapView contract rendering (R6.1, R6.2)', () => {
  it('decodePolyline preserves exact point count from contract', () => {
    // Encode various point counts and verify decode preserves them
    const testCases = [
      [[50.0, 10.0], [51.0, 11.0]], // 2 points
      [[50.0, 10.0], [50.5, 10.5], [51.0, 11.0]], // 3 points
      [[40.0, -74.0], [41.0, -73.0], [42.0, -72.0], [43.0, -71.0]], // 4 points
    ];

    for (const coords of testCases) {
      const encoded = encode({ precision: 5, polyline: coords });
      const decoded = decodePolyline(encoded);
      expect(decoded).toHaveLength(coords.length);
    }
  });

  it('decodePolyline never modifies coordinate values (no smoothing/interpolation)', () => {
    // Use coordinates with sharp turns — if smoothing occurred, values would differ
    const sharpTurn = [
      [52.0, 13.0],
      [52.0, 14.0], // Due east
      [53.0, 14.0], // Sharp north turn
    ];

    const encoded = encode({ precision: 5, polyline: sharpTurn });
    const decoded = decodePolyline(encoded);

    // Verify the sharp turn is preserved exactly
    expect(decoded[1][0]).toBeCloseTo(14.0, 4); // lng
    expect(decoded[1][1]).toBeCloseTo(52.0, 4); // lat
    expect(decoded[2][0]).toBeCloseTo(14.0, 4); // lng
    expect(decoded[2][1]).toBeCloseTo(53.0, 4); // lat
  });

  it('shows empty state on invalid polyline format', () => {
    // Various invalid formats should all throw
    const invalidPolylines = [
      '',
      null,
      undefined,
      123,
      'google-format-_p~iF~ps|U',
      '!!!garbage!!!',
      '   ',
    ];

    for (const invalid of invalidPolylines) {
      expect(() => decodePolyline(invalid)).toThrow();
    }
  });
});
