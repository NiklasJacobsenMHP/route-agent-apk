/**
 * Place autocomplete client.
 *
 * The browser never holds a HERE API key. Autosuggest requests are posted to the
 * same agent invocation endpoint as routing (`/api/invoke`) with `op: 'autosuggest'`;
 * the backend performs the upstream HERE call with the server-side key and returns
 * normalized PlaceSuggestion objects.
 *
 * Design reference: route-intent-suggestions spec — Autocomplete API Integration (R4).
 */

const AGENT_ENDPOINT = import.meta.env.VITE_AGENT_ENDPOINT || '/api/invoke';

/**
 * @typedef {Object} PlaceSuggestion
 * @property {string} id
 * @property {string} title - Place name (primary text)
 * @property {string} address - Locality / address context (secondary text)
 * @property {{lat: number, lng: number}} position
 */

/**
 * Extracts the `{ items }` payload from a backend response that may be plain JSON
 * or Server-Sent Events (the agent runtime wraps yielded chunks as `data:` lines,
 * sometimes double-encoded as a JSON string).
 *
 * @param {Response} response
 * @returns {Promise<{items: PlaceSuggestion[]}>}
 */
async function parsePayload(response) {
  const contentType = (response.headers && typeof response.headers.get === 'function')
    ? (response.headers.get('content-type') || '')
    : '';

  if (contentType.includes('text/event-stream')) {
    return parseSSE(await response.text());
  }

  try {
    return await response.json();
  } catch {
    return parseSSE(await response.text());
  }
}

/**
 * Parses SSE text, returning the last decodable `data:` JSON payload.
 * @param {string} text
 * @returns {{items: PlaceSuggestion[]}}
 */
function parseSSE(text) {
  let last = null;
  for (const line of text.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed.startsWith('data: ')) continue;
    try {
      let parsed = JSON.parse(trimmed.slice(6));
      if (typeof parsed === 'string') parsed = JSON.parse(parsed);
      last = parsed;
    } catch {
      // skip unparseable lines
    }
  }
  if (last !== null) return last;
  try {
    return JSON.parse(text);
  } catch {
    return { items: [] };
  }
}

/**
 * Fetch place suggestions for a partial query.
 *
 * Resolves to a (possibly empty) array of PlaceSuggestions. Never throws for
 * network/parse failures — callers treat any failure as "no suggestions" and the
 * dropdown closes silently (R1.6). Abort errors are re-thrown so callers can
 * distinguish a cancelled request from an empty result.
 *
 * @param {string} query - The partial text typed by the driver
 * @param {{lat: number, lng: number}|null} [bias] - Geographic bias (map center)
 * @param {Object} [opts]
 * @param {AbortSignal} [opts.signal] - Abort signal for cancellation
 * @param {number} [opts.limit=5] - Max suggestions to request
 * @param {typeof fetch} [opts.fetchFn] - Injectable fetch for testing
 * @returns {Promise<PlaceSuggestion[]>}
 */
export async function fetchPlaceSuggestions(query, bias, opts = {}) {
  const { signal, limit = 5, fetchFn = fetch } = opts;

  const body = { op: 'autosuggest', q: query, limit };
  if (bias && typeof bias.lat === 'number' && typeof bias.lng === 'number') {
    body.at = `${bias.lat},${bias.lng}`;
  }

  let response;
  try {
    response = await fetchFn(AGENT_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err && err.name === 'AbortError') throw err;
    return [];
  }

  if (!response || !response.ok) return [];

  try {
    const data = await parsePayload(response);
    return Array.isArray(data && data.items) ? data.items : [];
  } catch (err) {
    if (err && err.name === 'AbortError') throw err;
    return [];
  }
}
