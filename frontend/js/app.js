/**
 * Application entry point
 * Initializes empty state, probes backend, loads real data, wires navigation
 */

import { getState, setState } from './state.js';
import { initNavigation, showToast, navigateTo } from './navigation.js';
import { checkHealth, loadAllData } from './api.js';

function renderConnectionBanner() {
  const existing = document.getElementById('connectionBanner');
  if (existing) existing.remove();

  const { backendOnline, backendError } = getState();
  if (backendOnline === true || backendOnline === null) return;

  const main = document.querySelector('.main-wrapper');
  if (!main) return;

  const banner = document.createElement('div');
  banner.id = 'connectionBanner';
  banner.className = 'connection-banner';
  banner.setAttribute('role', 'alert');
  banner.innerHTML = `
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
    <span>Backend unavailable — live data cannot be retrieved. ${backendError ? escText(backendError) : 'Start the API server and retry.'}</span>
    <button class="banner-action" id="retryConnection">Retry connection</button>
  `;
  main.insertBefore(banner, main.firstChild);

  document.getElementById('retryConnection')?.addEventListener('click', async () => {
    banner.querySelector('span').textContent = 'Checking connection…';
    await bootstrapData();
    renderConnectionBanner();
    const section = getState().currentSection || 'overview';
    navigateTo(section, false);
  });
}

function escText(str) {
  const d = document.createElement('div');
  d.textContent = str ?? '';
  return d.innerHTML;
}

async function bootstrapData() {
  setState({ backendOnline: null, backendError: null });
  await checkHealth();
  await loadAllData();
}

async function init() {
  initNavigation();

  // Initial route render (may show empty / loading)
  const initial = location.hash.slice(1) || 'overview';
  navigateTo(['overview', 'students', 'courses', 'enrollments', 'analytics', 'database'].includes(initial) ? initial : 'overview', false);

  try {
    await bootstrapData();
  } catch (err) {
    console.error('Startup data load failed:', err);
  }

  renderConnectionBanner();

  // Re-render current section with loaded data (or empty/error states)
  navigateTo(getState().currentSection || 'overview', false);

  if (getState().backendOnline === true) {
    showToast('Connected', 'Live data loaded from the API.', 'success', 2500);
  } else if (getState().backendOnline === false) {
    showToast('Offline', 'Backend not reachable. Showing empty state — no sample data.', 'warning', 4000);
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
