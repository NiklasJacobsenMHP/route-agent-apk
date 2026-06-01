/**
 * Customer Frontend — Entry Point
 * Premium, map-centered navigation interface.
 * All state is in-memory; no browser storage of any kind.
 */

import './theme.css';
import './app-shell.css';
import './main-controls.css';
import './agent-controls.css';
import './route-controller.css';
import { createAppShell } from './AppShell.js';
import { createMapView } from './MapView.js';
import { createMainControls } from './MainControls.js';
import { createAgentControls } from './AgentControls.js';
import { createRouteController } from './RouteController.js';
import { createAutocompleteDropdown } from './AutocompleteDropdown.js';
import { createIntentSuggestionsBar } from './IntentSuggestionsBar.js';

// Mount the shell
const app = document.getElementById('app');
// optionsRegion still exists in the DOM (collapsed when empty) but is unused here.
const { mapRegion, controlsRegion } = createAppShell(app);

// Mount MapView into the map region (always visible)
const mapView = createMapView(mapRegion);

// --- Build one coherent control panel inside the controls region ---
// Each component clears its own mount node, so we give every section a dedicated
// container and order them as a single top-to-bottom flow.
const panel = document.createElement('div');
panel.className = 'control-panel';

const panelHeader = document.createElement('header');
panelHeader.className = 'control-panel__header';
panelHeader.innerHTML =
  '<h1 class="control-panel__title">Route Navigator</h1>' +
  '<p class="control-panel__subtitle">Plan a route, then make it your own.</p>';
panel.appendChild(panelHeader);

const routeFormMount = document.createElement('div');

const summaryContainer = document.createElement('div');
summaryContainer.className = 'route-controller__summary';

const statusContainer = document.createElement('div');
statusContainer.className = 'route-controller__status';

const agentMount = document.createElement('div');

panel.append(routeFormMount, summaryContainer, statusContainer, agentMount);
controlsRegion.appendChild(panel);

// The options region is no longer a detached panel — collapse it (CSS :empty).

// Place autocomplete factory — biases suggestions toward the current map center.
// The HERE key never reaches the browser; requests proxy through the backend.
const attachAutocomplete = (input, onSelect) =>
  createAutocompleteDropdown({
    input,
    onSelect,
    getLocationBias: () => mapView.getCenter(),
  });

// Route form (From / To / stops / Find route). Vehicle selection lives in the
// debug view now; the customer page routes with the default (non-sporty) profile.
const mainControls = createMainControls(routeFormMount, {
  defaultOrigin: '',
  getVehicleType: () => 'non-sporty',
  attachAutocomplete,
  onSubmit: (request) => {
    routeController.handleStructuredSubmit(request);
  },
});

// Container for the reshape chips — shown inside AgentControls once a route exists.
const intentSuggestionsContainer = document.createElement('div');
intentSuggestionsContainer.className = 'agent-controls__intent-slot';

// Assistant (secondary refinement tool)
const agentControls = createAgentControls(agentMount, {
  intentSuggestionsContainer,
  onSubmit: (text) => {
    routeController.handleConversationalSubmit(text);
  },
});

// Intent chips reshape the active route via a conversational turn.
const intentSuggestions = createIntentSuggestionsBar({
  container: intentSuggestionsContainer,
  onIntentSelect: (intent) =>
    routeController.handleConversationalSubmit(`make it ${intent}`),
});

// Create the RouteController — single owner of request issuance.
// Route-state callbacks keep the intent bar's visibility in lockstep with the
// rendered route (shown after a route exists, hidden when it is superseded).
const routeController = createRouteController({
  mapView,
  agentControls,
  summaryContainer,
  statusContainer,
  onRouteAvailable: () => {
    intentSuggestions.show();
    agentControls.showIntentSuggestions();
  },
  onRouteCleared: () => {
    intentSuggestions.hide();
    agentControls.hideIntentSuggestions();
  },
});

// Expose components for debugging/testing
export {
  mapView,
  mainControls,
  agentControls,
  intentSuggestions,
  routeController,
};
