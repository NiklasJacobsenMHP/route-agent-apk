/**
 * OverrideStore — In-memory store for simulation overrides.
 *
 * Holds location, weather, and telemetry overrides, each with an explicit
 * `simulated: true` flag. Provides an `active()` method returning the set of
 * currently active override keys, which drives badges and the global banner.
 *
 * Requirements: R6.2, R6.4
 * Design: Data Models / OverrideStore, Correctness Properties / Properties 2, 6
 */

/**
 * @typedef {{ place: { lat: number, lng: number, name?: string }; simulated: true }} LocationOverride
 * @typedef {{ category: string; segment: { start: number; end: number }; simulated: true }} WeatherOverride
 * @typedef {({ mode: "values"; engine_temp_c: number; tire_temp_c: number; ambient_temp_c?: number; simulated: true } | { mode: "absent"; simulated: true })} TelemetryOverride
 */

/**
 * @typedef {Object} OverrideStoreInstance
 * @property {() => string[]} active - Returns list of active override keys
 * @property {(override: LocationOverride) => void} setLocation
 * @property {() => LocationOverride|undefined} getLocation
 * @property {() => void} clearLocation
 * @property {(override: WeatherOverride) => void} setWeather
 * @property {() => WeatherOverride|undefined} getWeather
 * @property {() => void} clearWeather
 * @property {(override: TelemetryOverride) => void} setTelemetry
 * @property {() => TelemetryOverride|undefined} getTelemetry
 * @property {() => void} clearTelemetry
 * @property {() => void} clearAll
 * @property {(listener: (active: string[]) => void) => () => void} subscribe
 */

/**
 * Creates an OverrideStore instance. All state is in-memory only.
 *
 * @returns {OverrideStoreInstance}
 */
export function createOverrideStore() {
  /** @type {LocationOverride|undefined} */
  let location;
  /** @type {WeatherOverride|undefined} */
  let weather;
  /** @type {TelemetryOverride|undefined} */
  let telemetry;
  /** @type {("sporty"|"non-sporty")|undefined} */
  let vehicle;

  /** @type {Set<(active: string[]) => void>} */
  const listeners = new Set();

  function notify() {
    const current = active();
    for (const listener of listeners) {
      listener(current);
    }
  }

  /**
   * Returns the list of currently active override keys.
   * @returns {string[]}
   */
  function active() {
    const keys = [];
    if (location) keys.push('location');
    if (weather) keys.push('weather');
    if (telemetry) keys.push('telemetry');
    return keys;
  }

  /**
   * Sets a location override.
   * @param {LocationOverride} override
   */
  function setLocation(override) {
    location = { ...override, simulated: true };
    notify();
  }

  /**
   * Gets the current location override.
   * @returns {LocationOverride|undefined}
   */
  function getLocation() {
    return location;
  }

  /** Clears the location override. */
  function clearLocation() {
    location = undefined;
    notify();
  }

  /**
   * Sets a weather override.
   * @param {WeatherOverride} override
   */
  function setWeather(override) {
    weather = { ...override, simulated: true };
    notify();
  }

  /**
   * Gets the current weather override.
   * @returns {WeatherOverride|undefined}
   */
  function getWeather() {
    return weather;
  }

  /** Clears the weather override. */
  function clearWeather() {
    weather = undefined;
    notify();
  }

  /**
   * Sets a telemetry override.
   * @param {TelemetryOverride} override
   */
  function setTelemetry(override) {
    telemetry = { ...override, simulated: true };
    notify();
  }

  /**
   * Gets the current telemetry override.
   * @returns {TelemetryOverride|undefined}
   */
  function getTelemetry() {
    return telemetry;
  }

  /** Clears the telemetry override. */
  function clearTelemetry() {
    telemetry = undefined;
    notify();
  }

  /**
   * Sets the selected vehicle type (debug-only control).
   * Unlike the other overrides this is not surfaced in `active()` — it is always
   * present on the request, mirroring the production default.
   * @param {"sporty"|"non-sporty"} type
   */
  function setVehicle(type) {
    vehicle = type;
    notify();
  }

  /**
   * Gets the selected vehicle type, or undefined if not set.
   * @returns {("sporty"|"non-sporty")|undefined}
   */
  function getVehicle() {
    return vehicle;
  }

  /**
   * Clears all overrides at once, returning to a fully real configuration.
   * (R6.4: one-shot clear)
   */
  function clearAll() {
    location = undefined;
    weather = undefined;
    telemetry = undefined;
    // vehicle is a persistent selection, not a simulation override — left intact.
    notify();
  }

  /**
   * Subscribes to override state changes.
   * @param {(active: string[]) => void} listener
   * @returns {() => void} Unsubscribe function
   */
  function subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  return {
    active,
    setLocation,
    getLocation,
    clearLocation,
    setWeather,
    getWeather,
    clearWeather,
    setTelemetry,
    getTelemetry,
    clearTelemetry,
    setVehicle,
    getVehicle,
    clearAll,
    subscribe,
  };
}
