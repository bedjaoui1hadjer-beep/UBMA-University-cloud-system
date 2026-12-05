/**
 * API communication layer
 * Talks only to the Python backend. No mock fallbacks.
 */

import { getState, setState } from './state.js';

const BASE_URL = 'https://ubma-university-cloud-system.onrender.com/api';

export class ApiError extends Error {
  constructor(message, status = 0, code = null, details = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request(path, options = {}) {
  const url = `${BASE_URL}${path}`;
  let res;
  try {
    res = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...options.headers },
      ...options,
    });
  } catch (err) {
    setState({ backendOnline: false, backendError: err.message || 'Network error' });
    throw new ApiError('Backend unavailable. Check that the API server is running.', 0);
  }

  setState({ backendOnline: true, backendError: null });

  if (!res.ok) {
    let message = res.statusText;
    let code = null;
    let details = null;
    try {
      const body = await res.json();
      message = body.message || body.error || message;
      code = typeof body.error === 'string' ? body.error : null;
      details = body.details || null;
      // Validation errors: append the per-field messages so the toast is specific
      if (details?.fields) {
        message = `${message} ${Object.values(details.fields).join(' ')}`;
      }
    } catch { /* ignore */ }
    throw new ApiError(message || `HTTP ${res.status}`, res.status, code, details);
  }

  if (res.status === 204) return null;
  return await res.json();
}

/** Normalize API list payloads: either [] or { data: [] } */
function asList(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload.data)) return payload.data;
  return [];
}

/** Probe health endpoint */
export async function checkHealth() {
  try {
    const data = await request('/health');
    setState({ backendOnline: true, backendError: null });
    return data;
  } catch (err) {
    setState({ backendOnline: false, backendError: err.message });
    return null;
  }
}

/* Students */
export async function fetchStudents() {
  return request('/students');
}

export async function createStudent(payload) {
  return request('/students', { method: 'POST', body: JSON.stringify(payload) });
}

export async function updateStudent(id, payload) {
  return request(`/students/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function deleteStudent(id) {
  return request(`/students/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/* Courses */
export async function fetchCourses() {
  return request('/courses');
}

export async function createCourse(payload) {
  return request('/courses', { method: 'POST', body: JSON.stringify(payload) });
}

export async function updateCourse(id, payload) {
  return request(`/courses/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function deleteCourse(id) {
  return request(`/courses/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/* Enrollments */
export async function fetchEnrollments() {
  return request('/enrollments');
}

export async function createEnrollment(payload) {
  return request('/enrollments', { method: 'POST', body: JSON.stringify(payload) });
}

export async function updateEnrollment(id, payload) {
  return request(`/enrollments/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function deleteEnrollment(id) {
  return request(`/enrollments/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/* Analytics & Health */
export async function fetchAnalytics() {
  return request('/analytics');
}

export async function fetchHealth() {
  return request('/health');
}

/** MongoDB status: connection, database name, collections and live indexes */
export async function fetchDatabaseInfo() {
  return request('/database');
}

/** Reload courses only (seat counters change when enrollments change) */
export async function refreshCourses() {
  const res = await fetchCourses();
  setState({ courses: asList(res) });
}

/** Load all core collections into state. Empty arrays when offline or empty DB. */
export async function loadAllData() {
  setState({
    studentsLoading: true,
    coursesLoading: true,
    enrollmentsLoading: true,
    studentsError: null,
    coursesError: null,
    enrollmentsError: null,
  });

  const results = await Promise.allSettled([
    fetchStudents(),
    fetchCourses(),
    fetchEnrollments(),
  ]);

  const [studentsRes, coursesRes, enrollmentsRes] = results;

  if (studentsRes.status === 'fulfilled') {
    setState({ students: asList(studentsRes.value), studentsLoading: false, studentsError: null });
  } else {
    setState({
      students: [],
      studentsLoading: false,
      studentsError: studentsRes.reason?.message || 'Failed to load students',
    });
  }

  if (coursesRes.status === 'fulfilled') {
    setState({ courses: asList(coursesRes.value), coursesLoading: false, coursesError: null });
  } else {
    setState({
      courses: [],
      coursesLoading: false,
      coursesError: coursesRes.reason?.message || 'Failed to load courses',
    });
  }

  if (enrollmentsRes.status === 'fulfilled') {
    setState({ enrollments: asList(enrollmentsRes.value), enrollmentsLoading: false, enrollmentsError: null });
  } else {
    setState({
      enrollments: [],
      enrollmentsLoading: false,
      enrollmentsError: enrollmentsRes.reason?.message || 'Failed to load enrollments',
    });
  }

  return { online: getState().backendOnline === true };
}
