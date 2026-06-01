/**
 * DebugRouteController — Merges active overrides into routing requests and
 * exposes the raw, unredacted contract to the Inspector.
 *
 * Unlike the customer RouteController which sanitizes the contract (hiding
 * internal scoring fields), this controller preserves everything the agent
 * returns so developers can inspect full behavior.
 *
 * Overrides are applied exclusively to the request payload — they never alter
 * the agent's internal logic. A simulated run and a real run with identical
 * effective inputs produce identical contracts (Property 3).
 *
 * Requirements: R6.1, R6.3
 * Design: Components and Interfaces / DebugRouteController, Correctness Properties / Properties 1, 3
 */

import { invokeAgent } from '../agent.js';

/**
 * @typedef {Object} DebugRouteControllerDeps
 * @property {import('./OverrideStore.js').OverrideStoreInstance} overrideStore
 * @property {(contract: object|null) => void} onContract - Called with the raw contract on success
 * @property {(error: object|null) => void} onError - Called with the structured error on failure
 * @property {(loading: boolean) => void} [onLoading] - Called when loading state changes
 * @property {(payload: object) => Promise<object>} [invokeFn] - Injectable agent invocation for testing
 */

/**
 * @typedef {Object} DebugRouteControllerInstance
 * @property {(request: object) => Promise<void>} submit - Submit a routing request with overrides merged
 * @property {() => object|null} getContract - Get the last raw contract
 * @property {() => object|null} getLastRequest - Get the last merged request payload (for inspection)
 * @property {() => string[]} getActiveOverrides - Get list of active override keys at last request time
 * @property {() => void} destroy - Clean up
 */

/**
 * Builds the merged request payload by applying active overrides from the store.
 *
 * - Simulated origin replaces the location in the request
 * - Simulated telemetry is attached (or omitted when mode is "absent")
 * - Simulated weather is passed through the agent's weather-injection path
 *
 * @param {object} baseRequest - The original routing request
 * @param {import('./OverrideStore.js').OverrideStoreInstance} store - The override store
 * @returns {{ mergedPayload: object, appliedOverrides: string[] }}
 */
export function mergeOverrides(baseRequest, store) {
  const activeKeys = store.active();
  const appliedOverrides = [];

  // Start with a copy of the base request
  const mergedPayload = { ...baseRequest };

  // Location override: simulated origin replaces detected location
  const locationOverride = store.getLocation();
  if (locationOverride && activeKeys.includes('location')) {
    mergedPayload.origin = `${locationOverride.place.lat},${locationOverride.place.lng}`;
    mergedPayload.origin_simulated = true;
    appliedOverrides.push('location');
  }

  // Weather override: injected through the agent's weather-injection path
  const weatherOverride = store.getWeather();
  if (weatherOverride && activeKeys.includes('weather')) {
    mergedPayload.weather_override = {
      category: weatherOverride.category,
      segment: weatherOverride.segment,
    };
    mergedPayload.weather_simulated = true;
    appliedOverrides.push('weather');
  }

  // Telemetry override: attached or omitted per mode
  const telemetryOverride = store.getTelemetry();
  if (telemetryOverride && activeKeys.includes('telemetry')) {
    if (telemetryOverride.mode === 'absent') {
      // Explicitly absent — no telemetry in the request (exercises thermal_checked=false)
      mergedPayload.telemetry = null;
      mergedPayload.telemetry_absent = true;
    } else if (telemetryOverride.mode === 'values') {
      // Simulated values attached
      mergedPayload.telemetry = {
        engine_temp_c: telemetryOverride.engine_temp_c,
        tire_temp_c: telemetryOverride.tire_temp_c,
      };
      if (telemetryOverride.ambient_temp_c !== undefined) {
        mergedPayload.telemetry.ambient_temp_c = telemetryOverride.ambient_temp_c;
      }
    }
    mergedPayload.telemetry_simulated = true;
    appliedOverrides.push('telemetry');
  }

  // Vehicle type (debug-only selector). Always applied when set; not surfaced as
  // a toggled override, so it does not appear in the active-overrides badge list.
  const vehicleType = typeof store.getVehicle === 'function' ? store.getVehicle() : undefined;
  if (vehicleType) {
    mergedPayload.vehicle = { ...(mergedPayload.vehicle || {}), type: vehicleType };
  }

  return { mergedPayload, appliedOverrides };
}

/**
 * Creates a DebugRouteController instance.
 *
 * @param {DebugRouteControllerDeps} deps
 * @returns {DebugRouteControllerInstance}
 */
export function createDebugRouteController(deps) {
  const { overrideStore, onContract, onError, onLoading, invokeFn = invokeAgent } = deps;

  /** @type {object|null} */
  let currentContract = null;
  /** @type {object|null} */
  let lastRequest = null;
  /** @type {string[]} */
  let lastAppliedOverrides = [];
  let isLoading = false;

  /**
   * Submit a routing request. Active overrides from the store are merged into
   * the request payload before sending. The raw, unredacted contract is exposed
   * to the inspector on success.
   *
   * @param {object} request - Base routing request (origin, destination, vehicle, etc.)
   */
  async function submit(request) {
    if (isLoading) return;
    isLoading = true;
    if (onLoading) onLoading(true);
    onError(null);

    // Merge active overrides into the request payload (R6.3: overrides are inputs only)
    const { mergedPayload, appliedOverrides } = mergeOverrides(request, overrideStore);
    lastRequest = mergedPayload;
    lastAppliedOverrides = appliedOverrides;

    try {
      // Invoke the agent with the merged payload — agent logic is untouched
      const response = await invokeFn(mergedPayload);

      if (response && response.error) {
        // Structured error — expose in full to the inspector (R4.3)
        currentContract = null;
        onContract(null);
        onError(response);
      } else {
        // Raw, unredacted contract — expose everything to the inspector (R4.1)
        currentContract = response;
        onContract(response);
        onError(null);
      }
    } catch (err) {
      currentContract = null;
      onContract(null);
      onError({ error: err.message, type: 'network', raw: err });
    } finally {
      isLoading = false;
      if (onLoading) onLoading(false);
    }
  }

  /**
   * Returns the last raw, unredacted contract from the agent.
   * @returns {object|null}
   */
  function getContract() {
    return currentContract;
  }

  /**
   * Returns the last merged request payload (useful for inspection).
   * @returns {object|null}
   */
  function getLastRequest() {
    return lastRequest;
  }

  /**
   * Returns the list of override keys that were active at the time of the last request.
   * This drives badge visibility (R6.1: no override applied without a badge).
   * @returns {string[]}
   */
  function getActiveOverrides() {
    return lastAppliedOverrides;
  }

  /** Clean up state. */
  function destroy() {
    currentContract = null;
    lastRequest = null;
    lastAppliedOverrides = [];
  }

  return {
    submit,
    getContract,
    getLastRequest,
    getActiveOverrides,
    destroy,
  };
}
