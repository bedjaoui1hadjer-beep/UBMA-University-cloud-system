/**
 * Database monitoring — reflects real backend health only
 */

import { getState } from './state.js';
import { esc, formatDate } from './navigation.js';
import { fetchDatabaseInfo, loadAllData } from './api.js';
import { navigateTo } from './navigation.js';

export async function renderDatabase(workspace) {
  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="page-header">
        <div class="page-header-text">
          <h2>Database</h2>
          <p>MongoDB Atlas connection status and collection health.</p>
        </div>
        <div class="page-header-actions">
          <button class="btn btn-secondary" id="refreshDbBtn">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
            Refresh
          </button>
        </div>
      </div>
      <div id="dbContent">
        <div class="panel"><div class="state-block"><div class="skeleton skeleton-card" style="width:100%;height:120px"></div></div></div>
      </div>
    </div>
  `;

  workspace.querySelector('#refreshDbBtn')?.addEventListener('click', async () => {
    await loadAllData();
    await loadDbInfo(workspace);
  });

  await loadDbInfo(workspace);
}

async function loadDbInfo(workspace) {
  const content = workspace.querySelector('#dbContent');
  if (!content) return;

  const { backendOnline } = getState();
  let info = null;
  let infoError = null;
  try {
    info = (await fetchDatabaseInfo())?.data ?? null;
  } catch (err) {
    infoError = err.message;
  }

  // Connected only when the API itself reports a successful MongoDB ping
  const connected = backendOnline === true && info?.connected === true;
  const dbName = info?.database || '—';
  const statusClass = connected ? 'connected' : 'disconnected';
  const statusLabel = connected ? 'Connected' : 'Database connection unavailable';
  const collections = info?.collections || [];
  const indexes = (info?.indexes || [])
    .filter((idx) => idx.name !== '_id_')
    .map((idx) => ({
      collection: idx.collection,
      name: idx.name,
      keys: '{ ' + Object.entries(idx.keys).map(([k, v]) => `${k}: ${v}`).join(', ') + ' }',
      unique: idx.unique,
      partial: idx.partial_filter ? JSON.stringify(idx.partial_filter) : '',
    }));

  const now = new Date().toISOString();

  content.innerHTML = `
    <div class="db-status-grid">
      <div class="metric-card">
        <div class="metric-label">Connection Status</div>
        <div style="margin-top:var(--space-3)">
          <span class="status-dot ${statusClass}">${statusLabel}</span>
        </div>
      </div>
      <div class="metric-card">
        <div class="metric-label">Database Name</div>
        <div class="metric-value" style="font-size:var(--text-lg)">${esc(String(dbName))}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">Last Check</div>
        <div class="metric-value" style="font-size:var(--text-lg)">${formatDate(now)}</div>
        <div class="metric-change neutral">${new Date().toLocaleTimeString()}</div>
      </div>
    </div>

    <div class="dashboard-grid">
      <div class="panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">Collections</div>
            <div class="panel-subtitle">${connected ? 'Document counts from API' : 'Counts unavailable while offline'}</div>
          </div>
        </div>
        <div class="panel-body no-pad">
          <table class="data-table">
            <thead>
              <tr><th>Collection</th><th>Documents</th><th>Status</th></tr>
            </thead>
            <tbody>
              ${
                collections.length === 0
                  ? '<tr><td colspan="3">No collection information available.</td></tr>'
                  : collections
                      .map(
                        (c) => `
              <tr>
                <td><strong>${esc(c.name)}</strong></td>
                <td>${c.exists ? c.documents : '—'}</td>
                <td>${
                  !c.exists
                    ? '<span class="badge badge-error">Missing</span>'
                    : c.has_validator
                      ? '<span class="badge badge-success">OK · validated</span>'
                      : '<span class="badge badge-warning">No validator</span>'
                }</td>
              </tr>`
                      )
                      .join('')
              }
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">Connection Details</div>
            <div class="panel-subtitle">Runtime information</div>
          </div>
        </div>
        <div class="panel-body no-pad">
          <table class="db-info-table" style="width:100%">
            <tr><td>Provider</td><td>MongoDB Atlas</td></tr>
            <tr><td>Driver</td><td>PyMongo (via Python API)</td></tr>
            <tr><td>API Endpoint</td><td><code style="font-size:var(--text-xs)">localhost:8000/api</code></td></tr>
            <tr><td>Health Status</td><td><span class="status-dot ${statusClass}">${statusLabel}</span></td></tr>
            <tr><td>Server Version</td><td>${connected ? esc(String(info.server_version || '—')) : 'N/A'}</td></tr>
            <tr><td>Ping Latency</td><td>${connected ? esc(String(info.latency || '—')) : 'N/A'}</td></tr>
            <tr><td>Mode</td><td>${connected ? 'Live' : 'Disconnected'}</td></tr>
          </table>
        </div>
      </div>
    </div>

    <div class="panel" style="margin-top:var(--space-5)">
      <div class="panel-header">
        <div>
          <div class="panel-title">Indexes</div>
          <div class="panel-subtitle">Live indexes reported by MongoDB${info?.missing_indexes?.length ? ' — missing: ' + esc(info.missing_indexes.join(', ')) : ''}</div>
        </div>
      </div>
      <div class="panel-body no-pad">
        <div class="table-wrapper" style="border:none;border-radius:0">
          <table class="data-table">
            <thead>
              <tr><th>Collection</th><th>Index Name</th><th>Keys</th><th>Unique</th></tr>
            </thead>
            <tbody>
              ${indexes
                .map(
                  (idx) => `
                <tr>
                  <td>${esc(idx.collection)}</td>
                  <td><code class="cell-id">${esc(idx.name)}</code></td>
                  <td><code style="font-size:var(--text-xs);color:var(--color-text-secondary)">${esc(idx.keys)}${idx.partial ? ' partial ' + esc(idx.partial) : ''}</code></td>
                  <td>${idx.unique ? '<span class="badge badge-indigo">Unique</span>' : '<span class="badge badge-neutral">—</span>'}</td>
                </tr>`
                )
                .join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    ${
      !connected
        ? `<div class="panel" style="margin-top:var(--space-5);border-color:var(--color-error-border);background:var(--color-error-bg)">
        <div class="panel-body" style="display:flex;align-items:flex-start;gap:var(--space-3)">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--color-error)" stroke-width="2" style="flex-shrink:0;margin-top:2px"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
          <div>
            <div style="font-weight:var(--weight-semibold);font-size:var(--text-sm);color:var(--color-text)">Database connection unavailable</div>
            <div style="font-size:var(--text-xs);color:var(--color-text-secondary);margin-top:4px;line-height:1.5">
              ${infoError ? esc(infoError) + ' ' : ''}Unable to retrieve live database information. Check that the Python API is running and MongoDB Atlas is configured in <code>.env</code>. No fabricated connection status is shown.
            </div>
          </div>
        </div>
      </div>`
        : ''
    }
  `;
}
