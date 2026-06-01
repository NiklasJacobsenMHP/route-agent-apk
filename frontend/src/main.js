import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { decode } from '@here/flexpolyline';
import { invokeAgent } from './agent.js';

// ---------------------------------------------------------------------------
// Map setup
// ---------------------------------------------------------------------------

const map = L.map('map').setView([48.5, 10.0], 7); // Central Europe

L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '&copy; OpenStreetMap contributors',
  maxZoom: 18,
}).addTo(map);

// Markers and route layer
let originMarker = null;
let destMarker = null;
let routeLayer = null;
let clickCount = 0;

// ---------------------------------------------------------------------------
// Map click → set origin/destination
// ---------------------------------------------------------------------------

map.on('click', (e) => {
  const { lat, lng } = e.latlng;
  const coordStr = `${lat.toFixed(4)},${lng.toFixed(4)}`;

  if (clickCount % 2 === 0) {
    // Set origin
    document.getElementById('origin-input').value = coordStr;
    if (originMarker) map.removeLayer(originMarker);
    originMarker = L.marker([lat, lng], { title: 'Origin' }).addTo(map);
    originMarker.bindPopup('Origin').openPopup();
  } else {
    // Set destination
    document.getElementById('dest-input').value = coordStr;
    if (destMarker) map.removeLayer(destMarker);
    destMarker = L.marker([lat, lng], { title: 'Destination' }).addTo(map);
    destMarker.bindPopup('Destination').openPopup();
  }
  clickCount++;
});

// ---------------------------------------------------------------------------
// UI elements
// ---------------------------------------------------------------------------

const goBtn = document.getElementById('go-btn');
const loadingEl = document.getElementById('loading');
const errorEl = document.getElementById('error');
const resultsEl = document.getElementById('results');
const rationaleEl = document.getElementById('rationale');
const shapingEl = document.getElementById('shaping-details');
const scoresEl = document.getElementById('scores');
const summaryEl = document.getElementById('summary');

// ---------------------------------------------------------------------------
// Shape Route button
// ---------------------------------------------------------------------------

goBtn.addEventListener('click', async () => {
  const prompt = document.getElementById('intent-input').value.trim();
  const origin = document.getElementById('origin-input').value.trim();
  const destination = document.getElementById('dest-input').value.trim();
  const vehicleType = document.getElementById('vehicle-select').value;
  const maxDetour = parseFloat(document.getElementById('detour-select').value);

  // Validate
  if (!prompt) {
    showError('Please enter a driving intent (e.g. "make it scenic").');
    return;
  }
  if (!origin || !destination) {
    showError('Please set both origin and destination coordinates.');
    return;
  }

  // Build payload
  const payload = { prompt, origin, destination, max_detour: maxDetour };
  if (vehicleType) {
    payload.vehicle = { type: vehicleType };
  }

  // UI state
  hideError();
  hideResults();
  showLoading();
  goBtn.disabled = true;

  try {
    const response = await invokeAgent(payload);
    hideLoading();

    if (response.error) {
      showError(`Agent error: ${response.message || response.error}`);
      return;
    }

    displayRoute(response);
    displayResults(response);
  } catch (err) {
    hideLoading();
    showError(`Request failed: ${err.message}`);
  } finally {
    goBtn.disabled = false;
  }
});

// ---------------------------------------------------------------------------
// Display route on map
// ---------------------------------------------------------------------------

function displayRoute(response) {
  // Remove previous route
  if (routeLayer) {
    map.removeLayer(routeLayer);
  }

  const polylineStr = response.route?.polyline;
  if (!polylineStr) {
    showError('No polyline in response.');
    return;
  }

  // Decode HERE Flexible Polyline
  const decoded = decode(polylineStr);
  const latlngs = decoded.polyline.map(([lat, lng]) => [lat, lng]);

  if (latlngs.length === 0) {
    showError('Decoded polyline has no points.');
    return;
  }

  // Draw route
  routeLayer = L.polyline(latlngs, {
    color: '#2563eb',
    weight: 5,
    opacity: 0.8,
  }).addTo(map);

  // Fit map to route bounds
  map.fitBounds(routeLayer.getBounds(), { padding: [50, 50] });

  // Update markers
  const start = latlngs[0];
  const end = latlngs[latlngs.length - 1];

  if (originMarker) map.removeLayer(originMarker);
  originMarker = L.marker(start, { title: 'Origin' }).addTo(map).bindPopup('Origin');

  if (destMarker) map.removeLayer(destMarker);
  destMarker = L.marker(end, { title: 'Destination' }).addTo(map).bindPopup('Destination');
}

// ---------------------------------------------------------------------------
// Display results in sidebar
// ---------------------------------------------------------------------------

function displayResults(response) {
  const shaping = response.shaping || {};
  const scores = shaping.scores || {};
  const route = response.route || {};

  // Rationale
  rationaleEl.textContent = shaping.rationale || 'No rationale provided.';

  // Shaping details
  shapingEl.innerHTML = `
    <div class="detail-row"><span class="key">Intent</span><span>${shaping.intent || '—'}</span></div>
    <div class="detail-row"><span class="key">Assumed default</span><span>${shaping.assumed_default ? 'Yes' : 'No'}</span></div>
    <div class="detail-row"><span class="key">Iterations</span><span>${shaping.iterations ?? '—'}</span></div>
    <div class="detail-row"><span class="key">Degraded</span><span>${(shaping.degraded || []).join(', ') || 'None'}</span></div>
  `;

  // Scores as bars
  const axes = ['curvature', 'elevation', 'nature', 'street_quality', 'total'];
  scoresEl.innerHTML = axes.map(axis => {
    const val = scores[axis] ?? 0;
    const pct = (val * 100).toFixed(0);
    return `
      <div class="score-bar">
        <span class="label">${axis}</span>
        <div class="bar"><div class="bar-fill" style="width: ${pct}%"></div></div>
        <span class="value">${val.toFixed(2)}</span>
      </div>
    `;
  }).join('');

  // Summary
  const summary = route.summary || {};
  const distKm = summary.distance_m ? (summary.distance_m / 1000).toFixed(1) : '—';
  const durMin = summary.duration_s ? Math.round(summary.duration_s / 60) : '—';
  summaryEl.innerHTML = `
    <div class="detail-row"><span class="key">Distance</span><span>${distKm} km</span></div>
    <div class="detail-row"><span class="key">Duration</span><span>${durMin} min</span></div>
  `;

  showResults();
}

// ---------------------------------------------------------------------------
// UI helpers
// ---------------------------------------------------------------------------

function showLoading() { loadingEl.classList.remove('hidden'); }
function hideLoading() { loadingEl.classList.add('hidden'); }
function showError(msg) { errorEl.textContent = msg; errorEl.classList.remove('hidden'); }
function hideError() { errorEl.classList.add('hidden'); }
function showResults() { resultsEl.classList.remove('hidden'); }
function hideResults() { resultsEl.classList.add('hidden'); }
