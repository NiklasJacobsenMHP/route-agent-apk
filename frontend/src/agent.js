/**
 * Agent communication layer.
 *
 * Calls the deployed AgentCore Runtime endpoint and parses the SSE/JSON response.
 * The agent returns Server-Sent Events (SSE) where each `data:` line contains
 * a chunk of the response. For this agent, the full JSON output contract is
 * yielded as a single chunk.
 */

// The AgentCore Runtime endpoint URL.
// In production, this would be the deployed agent's invocation URL.
// For local dev, you can proxy through Vite or use the agentcore CLI.
const AGENT_ENDPOINT = import.meta.env.VITE_AGENT_ENDPOINT || '/api/invoke';

/**
 * Invoke the Route Shaping Agent with the given payload.
 *
 * @param {Object} payload - The request payload
 * @param {string} payload.prompt - The driving intent text
 * @param {string} payload.origin - Origin as "lat,lng"
 * @param {string} payload.destination - Destination as "lat,lng"
 * @param {Object} [payload.vehicle] - Optional vehicle profile
 * @returns {Promise<Object>} The parsed output contract or error object
 */
export async function invokeAgent(payload) {
  const response = await fetch(AGENT_ENDPOINT, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
  }

  const contentType = response.headers.get('content-type') || '';

  // Handle SSE (text/event-stream) — AgentCore Runtime returns SSE
  if (contentType.includes('text/event-stream')) {
    return parseSSEResponse(response);
  }

  // Handle plain JSON response (e.g. from a local proxy)
  if (contentType.includes('application/json')) {
    return response.json();
  }

  // Fallback: try to read as text and parse
  const text = await response.text();
  return parseResponseText(text);
}

/**
 * Parse an SSE response stream from AgentCore Runtime.
 * Each `data:` line contains a chunk. We concatenate all chunks
 * and parse the final result as JSON.
 */
async function parseSSEResponse(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let lastData = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    // Process complete lines
    const lines = buffer.split('\n');
    buffer = lines.pop(); // Keep incomplete line in buffer

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        lastData = line.slice(6); // Remove "data: " prefix
      }
    }
  }

  // Process any remaining buffer
  if (buffer.startsWith('data: ')) {
    lastData = buffer.slice(6);
  }

  if (!lastData) {
    throw new Error('No data received from agent');
  }

  // Try to parse as JSON — the agent may double-encode (string inside data:)
  try {
    let parsed = JSON.parse(lastData);
    // If the result is still a string, parse again (double-encoded JSON)
    if (typeof parsed === 'string') {
      parsed = JSON.parse(parsed);
    }
    return parsed;
  } catch {
    // If not JSON, wrap in an object
    return { raw_response: lastData };
  }
}

/**
 * Parse a plain text response (fallback).
 */
function parseResponseText(text) {
  // Try JSON first
  try {
    let parsed = JSON.parse(text);
    if (typeof parsed === 'string') parsed = JSON.parse(parsed);
    return parsed;
  } catch {
    // Look for JSON in SSE-like format
    const lines = text.split('\n');
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          let parsed = JSON.parse(line.slice(6));
          if (typeof parsed === 'string') parsed = JSON.parse(parsed);
          return parsed;
        } catch {
          continue;
        }
      }
    }
    return { raw_response: text };
  }
}
