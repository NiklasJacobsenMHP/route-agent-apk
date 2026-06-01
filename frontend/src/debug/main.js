/**
 * Debug View — Entry Point
 * Developer surface for simulating inputs and inspecting the full routing contract.
 * All state is in-memory; no browser storage of any kind.
 */

import './debug-shell.css';
import './location-override.css';
import './weather-override.css';
import './telemetry-override.css';
import './scenario-presets.css';
import './inspector.css';
import './debug-vehicle.css';
import { createOverrideStore } from './OverrideStore.js';
import { createDebugShell } from './DebugShell.js';
import { createLocationOverride } from './LocationOverride.js';
import { createWeatherOverride } from './WeatherOverride.js';
import { createTelemetryOverride } from './TelemetryOverride.js';
import { createScenarioPresets } from './ScenarioPresets.js';
import { createDebugRouteController } from './DebugRouteController.js';
import { createInspector } from './Inspector.js';
import { createCarSelector } from '../customer/CarSelector.js';

// Create the override store (in-memory only)
const store = createOverrideStore();

// Mount the debug shell
const app = document.getElementById('app');
const { mapRegion, overrideRegion, inspectorRegion } = createDebugShell(app, store);

// Vehicle selector (moved here from the customer page). Its own mount node, since
// CarSelector clears its container; the selection feeds the request payload.
const vehicleMount = document.createElement('div');
overrideRegion.appendChild(vehicleMount);
const carSelector = createCarSelector(vehicleMount);
store.setVehicle(carSelector.getVehicleType());
carSelector.subscribe((type) => store.setVehicle(type));

// Mount override editors into the override panel
const locationOverride = createLocationOverride(overrideRegion, store);
const weatherOverride = createWeatherOverride(overrideRegion, store);
const telemetryOverride = createTelemetryOverride(overrideRegion, store);

// Mount scenario presets
const scenarioPresets = createScenarioPresets(overrideRegion, store);

// Mount the inspector
const inspector = createInspector({ container: inspectorRegion });

// Create the debug route controller wired to the inspector
const routeController = createDebugRouteController({
  overrideStore: store,
  onContract: (contract) => inspector.setContract(contract),
  onError: (error) => inspector.setError(error),
});

// Expose for debugging/testing
export { store, mapRegion, overrideRegion, inspectorRegion, routeController, carSelector };
