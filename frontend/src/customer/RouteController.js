/**
 * RouteController — Single owner of request issuance and contract state.
 *
 * Two input paths:
 * - Structured (MainControls submit → RouteRequest)
 * - Conversational (AgentControls submit → text turn)
 *
 * Holds the returned contract and feeds MapView.
 * Shows a calm, non-technical empty/error state on failure with controls still usable.
 * Displays route summary in driver-facing units, hiding internal scoring fields.
 *
 * Requirements: R3.3, R4.4, R6.3, R6.4
 */

/**
 * @typedef {Object} RouteContract
 * @property {string} polyline
 * @property {Array<{type: string, lat: number, lng: number, name?: string}>} waypoints
 * @property {{distance_m: number, duration_s: number}} summary
 */

/**
 * @typedef {Object} RouteControllerDeps
 * @property {{setRoute: function, clear: function}} mapView
 * @property {{showQuestions?: function}} [agentControls]
 * @property {HTMLElement} summaryContainer - Element to render route summary into
 * @property {HTMLElement} statusContainer - Element to render status/error messages into
 * @property {typeof fetch} [fetchFn] - Injectable fetch for testing
 * @property {(contract: RouteContract) => void} [onRouteAvailable] - Called synchronously after a valid route is rendered
 * @property {() => void} [onRouteCleared] - Called synchronously when the route is cleared
 */

/**
 * @typedef {Object} RouteControllerInstance
 * @property {(request: object) => Promise<void>} handleStructuredSubmit
 * @property {(text: string) => Promise<void>} handleConversationalSubmit
 * @property {() => RouteContract|null} getContract
 * @property {() => void} destroy
 */

import { invokeAgent } from '../agent.js';

/**
 * Formats distance in meters to driver-facing units.
 * Uses km for distances >= 1000m, otherwise meters.
 * @param {number} meters
 * @returns {string}
 */
export function formatDistance(meters) {
  if (typeof meters !== 'number' || isNaN(meters)) return '';
  if (meters >= 1000) {
    const km = meters / 1000;
    return km >= 100 ? `${Math.round(km)} km` : `${km.toFixed(1)} km`;
  }
  return `${Math.round(meters)} m`;
}

/**
 * Formats duration in seconds to driver-facing units.
 * Uses hours + minutes for durations >= 3600s, otherwise minutes.
 * @param {number} seconds
 * @returns {string}
 */
export function formatDuration(seconds) {
  if (typeof seconds !== 'number' || isNaN(seconds)) return '';
  if (seconds < 60) return '< 1 min';
  const totalMinutes = Math.round(seconds / 60);
  if (totalMinutes >= 60) {
    const hours = Math.floor(totalMinutes / 60);
    const mins = totalMinutes % 60;
    return mins > 0 ? `${hours} h ${mins} min` : `${hours} h`;
  }
  return `${totalMinutes} min`;
}

/**
 * Strips internal scoring fields from a contract, returning only driver-facing data.
 * @param {object} response
 * @returns {RouteContract|null}
 */
export function sanitizeContract(response) {
  if (!response || !response.route) return null;

  const { polyline, waypoints, summary } = response.route;

  // Only keep driver-facing summary fields
  const safeSummary = summary
    ? { distance_m: summary.distance_m, duration_s: summary.duration_s }
    : undefined;

  return {
    polyline,
    waypoints: waypoints || [],
    summary: safeSummary,
  };
}

/**
 * Parses the response from the agent API.
 * The backend may return either plain JSON or Server-Sent Events (SSE) format
 * where each line is prefixed with "data: ". This function handles both.
 *
 * @param {Response} response
 * @returns {Promise<object>}
 */
async function parseResponse(response) {
  const contentType = (response.headers && typeof response.headers.get === 'function')
    ? (response.headers.get('content-type') || '')
    : '';

  // If it's explicitly SSE, parse as text stream
  if (contentType.includes('text/event-stream')) {
    return parseSSE(await response.text());
  }

  // Try JSON first (works for plain JSON responses and test mocks)
  try {
    return await response.json();
  } catch {
    // json() failed — likely SSE without proper content-type header
    // Re-read as text (need to use the body we already consumed, so this path
    // only works if response wasn't consumed yet — in practice the SSE case
    // is caught by content-type above)
    throw new Error('Unexpected response format');
  }
}

/**
 * Parses SSE-formatted text, extracting the last JSON data payload.
 * @param {string} text
 * @returns {object}
 */
function parseSSE(text) {
  const lines = text.split('\n');
  let lastData = null;

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith('data: ')) {
      const payload = trimmed.slice(6);
      try {
        let parsed = JSON.parse(payload);
        // Agent double-encodes: data: "{ ... }" — first parse gives a string, parse again
        if (typeof parsed === 'string') {
          parsed = JSON.parse(parsed);
        }
        lastData = parsed;
      } catch {
        // Not parseable, skip
      }
    }
  }

  if (lastData !== null) return lastData;
  return JSON.parse(text);
}

/**
 * Creates the RouteController.
 *
 * @param {RouteControllerDeps} deps
 * @returns {RouteControllerInstance}
 */
export function createRouteController(deps) {
  const {
    mapView,
    agentControls,
    summaryContainer,
    statusContainer,
    fetchFn,
    invokeFn,
    onRouteAvailable,
    onRouteCleared,
  } = deps;

  /** @type {RouteContract|null} */
  let currentContract = null;
  let isLoading = false;
  let lastOrigin = '';
  let lastDestination = '';
  let lastStopovers = [];
  let lastVehicle = undefined;

  // Initialize with empty state
  renderStatus('idle');

  /**
   * Show (or clear, when falsy) the agent's reasoning in AgentControls, if wired.
   * @param {string|undefined} text
   */
  function showReasoning(text) {
    if (!agentControls) return;
    if (text && typeof agentControls.showReasoning === 'function') {
      agentControls.showReasoning(text);
    } else if (typeof agentControls.clearReasoning === 'function') {
      agentControls.clearReasoning();
    }
  }

  /**
   * Handles a structured route request from MainControls.
   * @param {object} request - The RouteRequest from MainControls
   */
  async function handleStructuredSubmit(request) {
    lastOrigin = request.origin || '';
    lastDestination = request.destination || '';
    lastStopovers = Array.isArray(request.stopovers) ? request.stopovers : [];
    lastVehicle = request.vehicle;
    // A new structured route supersedes any existing one — clear route state so
    // intent suggestions hide until the new contract arrives (R3.2).
    if (currentContract !== null) {
      currentContract = null;
      showReasoning('');
      if (typeof onRouteCleared === 'function') onRouteCleared();
    }
    await issueRequest({
      prompt: request.prompt || 'balanced route',
      origin: request.origin || '',
      destination: request.destination || '',
      stopovers: lastStopovers,
      vehicle: request.vehicle,
    });
  }

  /**
   * Handles a conversational turn from AgentControls.
   * @param {string} text
   */
  async function handleConversationalSubmit(text) {
    await issueRequest({
      prompt: text,
      origin: lastOrigin || '',
      destination: lastDestination || '',
      stopovers: lastStopovers,
      vehicle: lastVehicle,
    });
  }

  /**
   * Issues a request to the routing API.
   * @param {object} body
   */
  async function issueRequest(body) {
    if (isLoading) return;
    isLoading = true;
    renderStatus('loading');

    try {
      const data = await (invokeFn || invokeAgent)(body);

      if (data.error) {
        throw new Error(data.message || data.error);
      }

      // Handle clarifying questions from the agent
      if (data.questions && data.questions.length > 0 && agentControls && agentControls.showQuestions) {
        agentControls.showQuestions(data.questions);
      }

      // Handle route contract
      const contract = sanitizeContract(data);
      if (contract && contract.polyline) {
        currentContract = contract;
        mapView.setRoute(contract);
        renderSummary(contract.summary);
        renderStatus('success');
        // Surface the agent's short reasoning under the prompt input. The
        // scoring fields stay hidden (R6.4); only the prose rationale is shown.
        showReasoning(data.shaping && data.shaping.rationale);
        // Notify observers synchronously with the map update (R3.1, R3.3).
        if (typeof onRouteAvailable === 'function') onRouteAvailable(contract);
      } else if (!data.questions || data.questions.length === 0) {
        renderStatus('empty');
        showReasoning('');
      } else {
        renderStatus('idle');
      }
    } catch (err) {
      console.error('[RouteController] Request failed:', err.message);
      renderStatus('error');
      showReasoning('');
    } finally {
      isLoading = false;
    }
  }

  /**
   * Renders the route summary in driver-facing units.
   * Hides internal scoring fields (R6.4).
   * @param {{distance_m: number, duration_s: number}} summary
   */
  function renderSummary(summary) {
    summaryContainer.innerHTML = '';

    if (!summary) return;

    const wrapper = document.createElement('div');
    wrapper.className = 'route-summary';
    wrapper.setAttribute('aria-label', 'Route summary');

    const distEl = document.createElement('span');
    distEl.className = 'route-summary__distance';
    distEl.textContent = formatDistance(summary.distance_m);

    const separator = document.createElement('span');
    separator.className = 'route-summary__separator';
    separator.setAttribute('aria-hidden', 'true');
    separator.textContent = '·';

    const durEl = document.createElement('span');
    durEl.className = 'route-summary__duration';
    durEl.textContent = formatDuration(summary.duration_s);

    wrapper.appendChild(distEl);
    wrapper.appendChild(separator);
    wrapper.appendChild(durEl);
    summaryContainer.appendChild(wrapper);
  }

  /**
   * Renders the status/error state.
   * @param {'idle'|'loading'|'success'|'error'|'empty'} state
   */
  function renderStatus(state) {
    statusContainer.innerHTML = '';

    if (state === 'idle' || state === 'success') {
      statusContainer.hidden = true;
      return;
    }

    statusContainer.hidden = false;

    const msg = document.createElement('div');
    msg.className = 'route-status';
    msg.setAttribute('role', 'status');
    msg.setAttribute('aria-live', 'polite');

    if (state === 'loading') {
      msg.classList.add('route-status--loading');
      msg.textContent = 'Finding your route…';
    } else if (state === 'error') {
      msg.classList.add('route-status--error');
      msg.textContent = 'Couldn\u2019t find a route. Please try again.';
    } else if (state === 'empty') {
      msg.classList.add('route-status--empty');
      msg.textContent = 'No route available. Try a different destination.';
    }

    statusContainer.appendChild(msg);
  }

  function destroy() {
    currentContract = null;
    summaryContainer.innerHTML = '';
    statusContainer.innerHTML = '';
  }

  return {
    handleStructuredSubmit,
    handleConversationalSubmit,
    getContract() {
      return currentContract;
    },
    destroy,
  };
}
