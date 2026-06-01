/**
 * MainControls — Unit Tests
 * Validates: Requirements R3.1, R3.2, R3.3, R3.4
 * Design: Components and Interfaces / MainControls
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createMainControls } from './MainControls.js';

describe('MainControls', () => {
  let container;
  let getVehicleType;
  let onSubmit;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    getVehicleType = vi.fn(() => 'non-sporty');
    onSubmit = vi.fn();
  });

  afterEach(() => {
    container.remove();
  });

  function mount(opts = {}) {
    return createMainControls(container, {
      defaultOrigin: opts.defaultOrigin ?? '',
      getVehicleType,
      onSubmit,
      ...opts,
    });
  }

  describe('Rendering (R3.1, R3.4)', () => {
    it('renders a form with aria-label', () => {
      mount();
      const form = container.querySelector('form.main-controls');
      expect(form).not.toBeNull();
      expect(form.getAttribute('aria-label')).toBe('Route planning');
    });

    it('renders a from input', () => {
      mount();
      const input = container.querySelector('input[name="origin"]');
      expect(input).not.toBeNull();
      expect(input.placeholder).toBe('Current location');
    });

    it('renders a to input', () => {
      mount();
      const input = container.querySelector('input[name="destination"]');
      expect(input).not.toBeNull();
      expect(input.placeholder).toBe('Destination');
    });

    it('renders an add stopover button', () => {
      mount();
      const btn = container.querySelector('.main-controls__add-stopover');
      expect(btn).not.toBeNull();
      expect(btn.textContent).toBe('+ Add stop');
    });

    it('renders a submit button', () => {
      mount();
      const btn = container.querySelector('.main-controls__submit');
      expect(btn).not.toBeNull();
      expect(btn.textContent).toBe('Find route');
    });

    it('clears existing container content on mount', () => {
      container.innerHTML = '<div class="region-placeholder">Controls Dock</div>';
      mount();
      expect(container.querySelector('.region-placeholder')).toBeNull();
      expect(container.querySelector('.main-controls')).not.toBeNull();
    });
  });

  describe('Default origin (R3.1)', () => {
    it('from input defaults to empty when no origin supplied', () => {
      mount();
      const input = container.querySelector('input[name="origin"]');
      expect(input.value).toBe('');
    });

    it('from input defaults to supplied origin', () => {
      mount({ defaultOrigin: 'Home' });
      const input = container.querySelector('input[name="origin"]');
      expect(input.value).toBe('Home');
    });
  });

  describe('Stopovers add/remove (R3.2)', () => {
    it('starts with no stopovers', () => {
      mount();
      const rows = container.querySelectorAll('.main-controls__stopover-row');
      expect(rows).toHaveLength(0);
    });

    it('adds a stopover input when add button is clicked', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      const rows = container.querySelectorAll('.main-controls__stopover-row');
      expect(rows).toHaveLength(1);
      const input = rows[0].querySelector('.main-controls__stopover-input');
      expect(input).not.toBeNull();
      expect(input.placeholder).toBe('Stop 1');
    });

    it('adds multiple stopovers in order', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      addBtn.click();
      addBtn.click();
      const rows = container.querySelectorAll('.main-controls__stopover-row');
      expect(rows).toHaveLength(3);
      expect(rows[0].querySelector('.main-controls__stopover-input').placeholder).toBe('Stop 1');
      expect(rows[1].querySelector('.main-controls__stopover-input').placeholder).toBe('Stop 2');
      expect(rows[2].querySelector('.main-controls__stopover-input').placeholder).toBe('Stop 3');
    });

    it('each stopover row has a remove button', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      const removeBtn = container.querySelector('.main-controls__remove-stopover');
      expect(removeBtn).not.toBeNull();
      expect(removeBtn.getAttribute('aria-label')).toBe('Remove stopover 1');
    });

    it('removes a stopover when remove button is clicked', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      addBtn.click();

      const firstRemove = container.querySelectorAll('.main-controls__remove-stopover')[0];
      firstRemove.click();

      const rows = container.querySelectorAll('.main-controls__stopover-row');
      expect(rows).toHaveLength(1);
    });

    it('re-indexes stopovers after removal', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      addBtn.click();
      addBtn.click();

      // Remove the middle one (index 1)
      const removeButtons = container.querySelectorAll('.main-controls__remove-stopover');
      removeButtons[1].click();

      const rows = container.querySelectorAll('.main-controls__stopover-row');
      expect(rows).toHaveLength(2);
      expect(rows[0].querySelector('.main-controls__stopover-input').placeholder).toBe('Stop 1');
      expect(rows[1].querySelector('.main-controls__stopover-input').placeholder).toBe('Stop 2');
      expect(rows[0].querySelector('.main-controls__remove-stopover').getAttribute('aria-label')).toBe('Remove stopover 1');
      expect(rows[1].querySelector('.main-controls__remove-stopover').getAttribute('aria-label')).toBe('Remove stopover 2');
    });
  });

  describe('Submit assembles RouteRequest (R3.3)', () => {
    it('does not submit without a destination', () => {
      mount();
      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
      expect(onSubmit).not.toHaveBeenCalled();
    });

    it('submits with destination only (no origin)', () => {
      mount();
      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'Berlin';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        destination: 'Berlin',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });
    });

    it('submits with origin and destination', () => {
      mount({ defaultOrigin: 'Munich' });
      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'Berlin';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        origin: 'Munich',
        destination: 'Berlin',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });
    });

    it('includes ordered stopovers in the request', () => {
      mount({ defaultOrigin: 'A' });
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      addBtn.click();

      const stopInputs = container.querySelectorAll('.main-controls__stopover-input');
      stopInputs[0].value = 'X';
      stopInputs[0].dispatchEvent(new Event('input'));
      stopInputs[1].value = 'Y';
      stopInputs[1].dispatchEvent(new Event('input'));

      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'B';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        origin: 'A',
        destination: 'B',
        stopovers: ['X', 'Y'],
        vehicle: { type: 'non-sporty' },
      });
    });

    it('excludes empty stopovers from the request', () => {
      mount();
      const addBtn = container.querySelector('.main-controls__add-stopover');
      addBtn.click();
      addBtn.click();

      const stopInputs = container.querySelectorAll('.main-controls__stopover-input');
      stopInputs[0].value = 'X';
      stopInputs[0].dispatchEvent(new Event('input'));
      // stopInputs[1] left empty

      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'B';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        destination: 'B',
        stopovers: ['X'],
        vehicle: { type: 'non-sporty' },
      });
    });

    it('includes the active vehicle type from getVehicleType', () => {
      getVehicleType.mockReturnValue('sporty');
      mount();

      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'Coast';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        destination: 'Coast',
        stopovers: [],
        vehicle: { type: 'sporty' },
      });
    });

    it('trims whitespace from origin and destination', () => {
      mount();
      const originInput = container.querySelector('input[name="origin"]');
      originInput.value = '  Munich  ';
      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = '  Berlin  ';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      expect(onSubmit).toHaveBeenCalledWith({
        origin: 'Munich',
        destination: 'Berlin',
        stopovers: [],
        vehicle: { type: 'non-sporty' },
      });
    });

    it('omits origin from request when from input is empty', () => {
      mount();
      const destInput = container.querySelector('input[name="destination"]');
      destInput.value = 'Berlin';

      const form = container.querySelector('form');
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

      const request = onSubmit.mock.calls[0][0];
      expect(request).not.toHaveProperty('origin');
    });
  });

  describe('Destroy', () => {
    it('removes the component from the DOM', () => {
      const controls = mount();
      expect(container.querySelector('.main-controls')).not.toBeNull();
      controls.destroy();
      expect(container.querySelector('.main-controls')).toBeNull();
    });
  });
});

describe('MainControls — autocomplete coordinate storage (R4.4)', () => {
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

  // Fake attachAutocomplete: records each input's onSelect so tests can simulate
  // a place selection, and returns a destroyable instance.
  function makeAttach() {
    const selectors = new Map();
    const destroyed = [];
    const attach = (input, onSelect) => {
      selectors.set(input, onSelect);
      return { destroy: () => destroyed.push(input) };
    };
    return { attach, selectors, destroyed };
  }

  function mount(attach) {
    return createMainControls(container, {
      getVehicleType: () => 'non-sporty',
      onSubmit,
      attachAutocomplete: attach,
    });
  }

  function submit() {
    container.querySelector('form.main-controls').dispatchEvent(new Event('submit'));
  }

  it('attaches autocomplete to the from and to inputs', () => {
    const { attach, selectors } = makeAttach();
    mount(attach);
    const inputs = [...selectors.keys()].map((i) => i.name);
    expect(inputs).toContain('origin');
    expect(inputs).toContain('destination');
  });

  it('sends stored coordinates as "lat,lng" when a place is selected', () => {
    const { attach, selectors } = makeAttach();
    mount(attach);

    const toInput = container.querySelector('input[name="destination"]');
    selectors.get(toInput)({ id: 'm1', title: 'Munich', address: 'Munich, DE', position: { lat: 48.137, lng: 11.575 } });

    submit();
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ destination: '48.137,11.575' }));
  });

  it('falls back to typed text when no place was selected', () => {
    const { attach } = makeAttach();
    mount(attach);

    const toInput = container.querySelector('input[name="destination"]');
    toInput.value = 'Somewhere St 12';

    submit();
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ destination: 'Somewhere St 12' }));
  });

  it('clears stored coordinates when the driver edits the field by hand', () => {
    const { attach, selectors } = makeAttach();
    mount(attach);

    const toInput = container.querySelector('input[name="destination"]');
    selectors.get(toInput)({ id: 'm1', title: 'Munich', address: 'Munich, DE', position: { lat: 48.137, lng: 11.575 } });
    // Driver now types something else
    toInput.value = 'Berlin';
    toInput.dispatchEvent(new Event('input'));

    submit();
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ destination: 'Berlin' }));
  });

  it('works without an attachAutocomplete factory (back-compat)', () => {
    const controls = createMainControls(container, {
      getVehicleType: () => 'non-sporty',
      onSubmit,
    });
    container.querySelector('input[name="destination"]').value = 'Munich';
    submit();
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ destination: 'Munich' }));
    controls.destroy();
  });
});
