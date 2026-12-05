/**
 * Application state management
 * Empty collections by default — data loaded from the backend API only
 */

const listeners = new Set();

const state = {
  currentSection: 'overview',
  sidebarCollapsed: false,
  sidebarMobileOpen: false,

  // Connection
  backendOnline: null, // null = checking, true/false after probe
  backendError: null,

  // Data (always from API — never seeded with mock records)
  students: [],
  courses: [],
  enrollments: [],

  studentsLoading: false,
  coursesLoading: false,
  enrollmentsLoading: false,

  studentsError: null,
  coursesError: null,
  enrollmentsError: null,

  filters: {
    students: { search: '', department: '', year: '', sort: 'name-asc', page: 1 },
    courses: { search: '', department: '', semester: '', sort: 'name-asc', page: 1 },
    enrollments: { search: '', status: '', semester: '', sort: 'date-desc', page: 1 },
  },

  pageSize: 8,
};

export function getState() {
  return state;
}

export function setState(partial) {
  Object.assign(state, partial);
  listeners.forEach((fn) => fn(state));
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function setFilter(section, key, value) {
  state.filters[section] = { ...state.filters[section], [key]: value };
  if (key !== 'page') state.filters[section].page = 1;
  listeners.forEach((fn) => fn(state));
}

export function getFilter(section) {
  return state.filters[section];
}

/** Canonical department list for form selects (not business records) */
export const DEPARTMENTS = [
  'Computer Science',
  'Mathematics',
  'Physics',
  'Electrical Engineering',
  'Chemistry',
  'Biology',
];
