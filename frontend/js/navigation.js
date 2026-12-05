/**
 * Navigation & shared UI utilities
 */

import { getState, setState } from './state.js';
import { renderOverview } from './overview.js';
import { renderStudents } from './students.js';
import { renderCourses } from './courses.js';
import { renderEnrollments } from './enrollments.js';
import { renderAnalytics } from './analytics.js';
import { renderDatabase } from './database.js';

const SECTION_TITLES = {
  overview: 'Overview',
  students: 'Students',
  courses: 'Courses',
  enrollments: 'Enrollments',
  analytics: 'Analytics',
  database: 'Database',
};

const RENDERERS = {
  overview: renderOverview,
  students: renderStudents,
  courses: renderCourses,
  enrollments: renderEnrollments,
  analytics: renderAnalytics,
  database: renderDatabase,
};

export function initNavigation() {
  const navItems = document.querySelectorAll('.nav-item');
  navItems.forEach((item) => {
    item.addEventListener('click', (e) => {
      e.preventDefault();
      const section = item.dataset.section;
      navigateTo(section);
    });
  });

  // Sidebar collapse
  const collapseBtn = document.getElementById('sidebarCollapseBtn');
  if (collapseBtn) {
    collapseBtn.addEventListener('click', () => {
      const sidebar = document.getElementById('sidebar');
      const collapsed = !getState().sidebarCollapsed;
      setState({ sidebarCollapsed: collapsed });
      sidebar.classList.toggle('collapsed', collapsed);
    });
  }

  // Mobile menu
  const mobileBtn = document.getElementById('mobileMenuBtn');
  const overlay = document.getElementById('sidebarOverlay');
  const sidebar = document.getElementById('sidebar');

  function closeMobile() {
    setState({ sidebarMobileOpen: false });
    sidebar.classList.remove('mobile-open');
    overlay.classList.remove('visible');
    overlay.setAttribute('aria-hidden', 'true');
  }

  if (mobileBtn) {
    mobileBtn.addEventListener('click', () => {
      const open = !getState().sidebarMobileOpen;
      setState({ sidebarMobileOpen: open });
      sidebar.classList.toggle('mobile-open', open);
      overlay.classList.toggle('visible', open);
      overlay.setAttribute('aria-hidden', String(!open));
    });
  }

  if (overlay) {
    overlay.addEventListener('click', closeMobile);
  }

  // Hash routing
  window.addEventListener('hashchange', () => {
    const hash = location.hash.slice(1) || 'overview';
    if (SECTION_TITLES[hash]) navigateTo(hash, false);
  });

  // Global search shortcut
  document.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
      e.preventDefault();
      document.getElementById('globalSearch')?.focus();
    }
    if (e.key === 'Escape') {
      closeMobile();
      closeModal();
    }
  });

  // Initial route
  const initial = location.hash.slice(1) || 'overview';
  navigateTo(SECTION_TITLES[initial] ? initial : 'overview', false);
}

export function navigateTo(section, updateHash = true) {
  if (!SECTION_TITLES[section]) return;

  setState({ currentSection: section, sidebarMobileOpen: false });

  // Update nav active state
  document.querySelectorAll('.nav-item').forEach((item) => {
    const active = item.dataset.section === section;
    item.classList.toggle('active', active);
    if (active) item.setAttribute('aria-current', 'page');
    else item.removeAttribute('aria-current');
  });

  // Close mobile sidebar
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  sidebar?.classList.remove('mobile-open');
  overlay?.classList.remove('visible');
  overlay?.setAttribute('aria-hidden', 'true');

  // Update topbar
  document.getElementById('pageTitle').textContent = SECTION_TITLES[section];
  const breadcrumb = document.getElementById('breadcrumb');
  if (breadcrumb) {
    breadcrumb.innerHTML = `
      <span class="breadcrumb-item">Home</span>
      <span class="breadcrumb-sep" aria-hidden="true">/</span>
      <span class="breadcrumb-item current">${SECTION_TITLES[section]}</span>
    `;
  }

  if (updateHash) {
    history.replaceState(null, '', `#${section}`);
  }

  // Render section
  const workspace = document.getElementById('workspace');
  if (workspace && RENDERERS[section]) {
    RENDERERS[section](workspace);
  }
}

/* ---------- Toast notifications ---------- */
export function showToast(title, message = '', type = 'info', duration = 3500) {
  const container = document.getElementById('toastContainer');
  if (!container) return;

  const icons = {
    success: `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#16A34A" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>`,
    error: `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#DC2626" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>`,
    warning: `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#D97706" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
    info: `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>`,
  };

  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.setAttribute('role', 'alert');
  toast.innerHTML = `
    ${icons[type] || icons.info}
    <div class="toast-content">
      <div class="toast-title">${esc(title)}</div>
      ${message ? `<div class="toast-message">${esc(message)}</div>` : ''}
    </div>
    <button class="toast-close" aria-label="Dismiss">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
    </button>
  `;

  toast.querySelector('.toast-close').addEventListener('click', () => removeToast(toast));
  container.appendChild(toast);

  if (duration > 0) {
    setTimeout(() => removeToast(toast), duration);
  }
}

function removeToast(toast) {
  toast.classList.add('removing');
  setTimeout(() => toast.remove(), 200);
}

/* ---------- Modal ---------- */
export function openModal(html, { size = '' } = {}) {
  const root = document.getElementById('modalRoot');
  if (!root) return;

  root.innerHTML = `
    <div class="modal-backdrop" data-close></div>
    <div class="modal ${size}" role="dialog" aria-modal="true">
      ${html}
    </div>
  `;
  root.classList.add('open');
  root.setAttribute('aria-hidden', 'false');

  root.querySelectorAll('[data-close]').forEach((el) => {
    el.addEventListener('click', closeModal);
  });

  // Focus first input
  const firstInput = root.querySelector('input, select, textarea, button');
  if (firstInput) setTimeout(() => firstInput.focus(), 50);
}

export function closeModal() {
  const root = document.getElementById('modalRoot');
  if (!root) return;
  root.classList.remove('open');
  root.setAttribute('aria-hidden', 'true');
  root.innerHTML = '';
}

/* ---------- Confirm dialog ---------- */
export function confirmDialog({ title, message, confirmLabel = 'Confirm', danger = false }) {
  return new Promise((resolve) => {
    openModal(`
      <div class="modal-header">
        <h2 class="modal-title">${esc(title)}</h2>
        <button class="modal-close" data-close aria-label="Close">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        </button>
      </div>
      <div class="modal-body">
        <p style="font-size:var(--text-sm);color:var(--color-text-secondary);line-height:1.6">${esc(message)}</p>
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" data-close data-cancel>Cancel</button>
        <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-confirm>${esc(confirmLabel)}</button>
      </div>
    `, { size: 'modal-sm' });

    const root = document.getElementById('modalRoot');
    root.querySelector('[data-confirm]').addEventListener('click', () => {
      closeModal();
      resolve(true);
    });
    root.querySelectorAll('[data-cancel], [data-close]').forEach((el) => {
      el.addEventListener('click', () => {
        closeModal();
        resolve(false);
      });
    });
  });
}

/* ---------- Helpers ---------- */
export function esc(str) {
  const d = document.createElement('div');
  d.textContent = str ?? '';
  return d.innerHTML;
}

export function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function initials(first, last) {
  return `${(first || '')[0] || ''}${(last || '')[0] || ''}`.toUpperCase();
}

export function capacityClass(current, max) {
  const pct = max ? (current / max) * 100 : 0;
  if (pct >= 95) return 'full';
  if (pct >= 80) return 'warn';
  return 'ok';
}

export function paginate(items, page, pageSize) {
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const p = Math.min(Math.max(1, page), totalPages);
  const start = (p - 1) * pageSize;
  return {
    items: items.slice(start, start + pageSize),
    page: p,
    totalPages,
    total,
    start: total === 0 ? 0 : start + 1,
    end: Math.min(start + pageSize, total),
  };
}

export function renderPagination(pag, onPage) {
  if (pag.totalPages <= 1 && pag.total <= pag.end) {
    return `<div class="pagination"><div class="pagination-info">${pag.total} result${pag.total !== 1 ? 's' : ''}</div></div>`;
  }

  let buttons = '';
  buttons += `<button class="page-btn" data-page="${pag.page - 1}" ${pag.page <= 1 ? 'disabled' : ''} aria-label="Previous page">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 18 9 12 15 6"/></svg>
  </button>`;

  const pages = [];
  for (let i = 1; i <= pag.totalPages; i++) {
    if (i === 1 || i === pag.totalPages || (i >= pag.page - 1 && i <= pag.page + 1)) {
      pages.push(i);
    } else if (pages[pages.length - 1] !== '…') {
      pages.push('…');
    }
  }

  pages.forEach((p) => {
    if (p === '…') {
      buttons += `<span class="page-btn" style="cursor:default">…</span>`;
    } else {
      buttons += `<button class="page-btn ${p === pag.page ? 'active' : ''}" data-page="${p}" aria-label="Page ${p}" ${p === pag.page ? 'aria-current="page"' : ''}>${p}</button>`;
    }
  });

  buttons += `<button class="page-btn" data-page="${pag.page + 1}" ${pag.page >= pag.totalPages ? 'disabled' : ''} aria-label="Next page">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg>
  </button>`;

  return `
    <div class="pagination">
      <div class="pagination-info">Showing ${pag.start}–${pag.end} of ${pag.total}</div>
      <div class="pagination-controls">${buttons}</div>
    </div>
  `;
}

export function bindPagination(container, onPage) {
  container.querySelectorAll('.page-btn[data-page]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const page = parseInt(btn.dataset.page, 10);
      if (!isNaN(page)) onPage(page);
    });
  });
}
