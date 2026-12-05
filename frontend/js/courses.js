/**
 * Courses Management
 */

import { getState, setState, setFilter, getFilter, DEPARTMENTS } from './state.js';
import {
  openModal, closeModal, confirmDialog, showToast, esc,
  paginate, renderPagination, bindPagination, capacityClass,
} from './navigation.js';
import { createCourse, updateCourse, deleteCourse } from './api.js';

export function renderCourses(workspace) {
  const state = getState();
  const filters = getFilter('courses');

  let filtered = [...state.courses];

  if (filters.search) {
    const q = filters.search.toLowerCase();
    filtered = filtered.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.course_id.toLowerCase().includes(q) ||
        (c.instructor || '').toLowerCase().includes(q)
    );
  }
  if (filters.department) filtered = filtered.filter((c) => c.department === filters.department);
  if (filters.semester) filtered = filtered.filter((c) => c.semester === filters.semester);

  const [sortKey, sortDir] = (filters.sort || 'name-asc').split('-');
  filtered.sort((a, b) => {
    let av, bv;
    if (sortKey === 'name') { av = a.name.toLowerCase(); bv = b.name.toLowerCase(); }
    else if (sortKey === 'enrollment') { av = a.current_enrollment; bv = b.current_enrollment; }
    else if (sortKey === 'credits') { av = a.credits; bv = b.credits; }
    else { av = a.course_id; bv = b.course_id; }
    if (av < bv) return sortDir === 'asc' ? -1 : 1;
    if (av > bv) return sortDir === 'asc' ? 1 : -1;
    return 0;
  });

  const semesters = [...new Set(state.courses.map((c) => c.semester))].sort();
  const pag = paginate(filtered, filters.page, state.pageSize);

  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="page-header">
        <div class="page-header-text">
          <h2>Courses</h2>
          <p>Manage UBMA course offerings, capacity, instructors, and schedules.</p>
        </div>
        <div class="page-header-actions">
          <button class="btn btn-primary" id="addCourseBtn">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            Add Course
          </button>
        </div>
      </div>

      <div class="table-toolbar">
        <div class="table-search">
          <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          <input type="search" id="courseSearch" placeholder="Search courses…" value="${esc(filters.search)}" aria-label="Search courses">
        </div>
        <select class="filter-select" id="courseDeptFilter" aria-label="Filter by department">
          <option value="">All departments</option>
          ${DEPARTMENTS.map((d) => `<option value="${esc(d)}" ${filters.department === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
        </select>
        <select class="filter-select" id="semesterFilter" aria-label="Filter by semester">
          <option value="">All semesters</option>
          ${semesters.map((s) => `<option value="${esc(s)}" ${filters.semester === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}
        </select>
        <select class="filter-select" id="courseSort" aria-label="Sort by">
          <option value="name-asc" ${filters.sort === 'name-asc' ? 'selected' : ''}>Name A–Z</option>
          <option value="name-desc" ${filters.sort === 'name-desc' ? 'selected' : ''}>Name Z–A</option>
          <option value="enrollment-desc" ${filters.sort === 'enrollment-desc' ? 'selected' : ''}>Enrollment High–Low</option>
          <option value="credits-desc" ${filters.sort === 'credits-desc' ? 'selected' : ''}>Credits High–Low</option>
        </select>
      </div>

      ${
        pag.total === 0
          ? `<div class="panel"><div class="state-block">
              <div class="state-icon"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg></div>
              <div class="state-title">No courses yet</div>
              <div class="state-message">Courses will appear here once they are added to the database.</div>
              <button class="btn btn-primary" id="emptyAddCourse">Add Course</button>
            </div></div>`
          : `<div class="table-wrapper">
            <table class="data-table" aria-label="Courses">
              <thead>
                <tr>
                  <th>Course ID</th>
                  <th>Name</th>
                  <th>Department</th>
                  <th>Instructor</th>
                  <th>Credits</th>
                  <th>Semester</th>
                  <th>Capacity</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pag.items
                  .map((c) => {
                    const available = c.max_capacity - c.current_enrollment;
                    const cls = capacityClass(c.current_enrollment, c.max_capacity);
                    const pct = c.max_capacity ? Math.round((c.current_enrollment / c.max_capacity) * 100) : 0;
                    return `
                    <tr data-id="${esc(c.course_id)}">
                      <td><span class="cell-id">${esc(c.course_id)}</span></td>
                      <td><div class="cell-name">${esc(c.name)}</div></td>
                      <td><span class="badge badge-indigo">${esc(c.department)}</span></td>
                      <td>${esc(c.instructor)}</td>
                      <td>${c.credits}</td>
                      <td>${esc(c.semester)}</td>
                      <td>
                        <div class="capacity-bar">
                          <div class="capacity-track">
                            <div class="capacity-fill ${cls}" style="width:${pct}%"></div>
                          </div>
                          <span class="capacity-text">${c.current_enrollment}/${c.max_capacity}</span>
                        </div>
                      </td>
                      <td>
                        <div class="table-actions">
                          <button class="btn-icon" data-action="view" title="View" aria-label="View ${esc(c.name)}">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                          </button>
                          <button class="btn-icon" data-action="edit" title="Edit" aria-label="Edit ${esc(c.name)}">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                          </button>
                          <button class="btn-icon danger" data-action="delete" title="Delete" aria-label="Delete ${esc(c.name)}">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                          </button>
                        </div>
                      </td>
                    </tr>`;
                  })
                  .join('')}
              </tbody>
            </table>
          </div>
          ${renderPagination(pag)}`
      }
    </div>
  `;

  let searchTimer;
  workspace.querySelector('#courseSearch')?.addEventListener('input', (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      setFilter('courses', 'search', e.target.value.trim());
      renderCourses(workspace);
    }, 250);
  });
  workspace.querySelector('#courseDeptFilter')?.addEventListener('change', (e) => {
    setFilter('courses', 'department', e.target.value);
    renderCourses(workspace);
  });
  workspace.querySelector('#semesterFilter')?.addEventListener('change', (e) => {
    setFilter('courses', 'semester', e.target.value);
    renderCourses(workspace);
  });
  workspace.querySelector('#courseSort')?.addEventListener('change', (e) => {
    setFilter('courses', 'sort', e.target.value);
    renderCourses(workspace);
  });
  workspace.querySelector('#addCourseBtn')?.addEventListener('click', () => openCourseForm());
  workspace.querySelector('#emptyAddCourse')?.addEventListener('click', () => openCourseForm());

  bindPagination(workspace, (page) => {
    setFilter('courses', 'page', page);
    renderCourses(workspace);
  });

  workspace.querySelectorAll('tr[data-id]').forEach((row) => {
    const id = row.dataset.id;
    const course = state.courses.find((c) => c.course_id === id);
    row.querySelector('[data-action="view"]')?.addEventListener('click', () => viewCourse(course));
    row.querySelector('[data-action="edit"]')?.addEventListener('click', () => openCourseForm(course));
    row.querySelector('[data-action="delete"]')?.addEventListener('click', () => handleDelete(course, workspace));
  });
}

function openCourseForm(course = null) {
  const isEdit = !!course;
  openModal(
    `
    <div class="modal-header">
      <h2 class="modal-title">${isEdit ? 'Edit Course' : 'Add Course'}</h2>
      <button class="modal-close" data-close aria-label="Close">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-body">
      <form id="courseForm" novalidate>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="courseId">Course ID <span class="required">*</span></label>
            <input class="form-input" id="courseId" name="course_id" required value="${esc(course?.course_id || '')}" ${isEdit ? 'readonly' : ''} placeholder="e.g. CS-301">
            <div class="form-error" id="err-courseId" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="courseName">Course name <span class="required">*</span></label>
            <input class="form-input" id="courseName" name="name" required value="${esc(course?.name || '')}">
            <div class="form-error" id="err-courseName" hidden></div>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="courseDept">Department <span class="required">*</span></label>
            <select class="form-select" id="courseDept" name="department" required>
              <option value="">Select department</option>
              ${DEPARTMENTS.map((d) => `<option value="${esc(d)}" ${course?.department === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
            </select>
            <div class="form-error" id="err-courseDept" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="instructor">Instructor <span class="required">*</span></label>
            <input class="form-input" id="instructor" name="instructor" required value="${esc(course?.instructor || '')}">
            <div class="form-error" id="err-instructor" hidden></div>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="credits">Credits <span class="required">*</span></label>
            <input class="form-input" id="credits" name="credits" type="number" min="1" max="10" required value="${course?.credits ?? 3}">
            <div class="form-error" id="err-credits" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="semester">Semester <span class="required">*</span></label>
            <input class="form-input" id="semester" name="semester" required value="${esc(course?.semester || 'Fall 2024')}" placeholder="e.g. Fall 2024">
            <div class="form-error" id="err-semester" hidden></div>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="maxCapacity">Maximum capacity <span class="required">*</span></label>
          <input class="form-input" id="maxCapacity" name="max_capacity" type="number" min="1" required value="${course?.max_capacity ?? 40}">
          <div class="form-error" id="err-maxCapacity" hidden></div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? 'Save Changes' : 'Add Course'}</button>
        </div>
      </form>
    </div>
  `,
    { size: 'modal-lg' }
  );

  document.getElementById('courseForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const data = {
      course_id: form.course_id.value.trim().toUpperCase(),
      name: form.name.value.trim(),
      department: form.department.value,
      instructor: form.instructor.value.trim(),
      credits: parseInt(form.credits.value, 10),
      semester: form.semester.value.trim(),
      max_capacity: parseInt(form.max_capacity.value, 10),
      current_enrollment: course?.current_enrollment || 0,
    };

    let valid = true;
    const setErr = (id, msg) => {
      const el = document.getElementById(`err-${id}`);
      const input = document.getElementById(id);
      if (msg) { el.textContent = msg; el.hidden = false; input?.classList.add('error'); valid = false; }
      else { el.hidden = true; input?.classList.remove('error'); }
    };

    setErr('courseId', data.course_id ? '' : 'Course ID is required');
    setErr('courseName', data.name ? '' : 'Course name is required');
    setErr('courseDept', data.department ? '' : 'Department is required');
    setErr('instructor', data.instructor ? '' : 'Instructor is required');
    setErr('credits', data.credits >= 1 ? '' : 'Credits must be at least 1');
    setErr('semester', data.semester ? '' : 'Semester is required');
    setErr('maxCapacity', data.max_capacity >= 1 ? '' : 'Capacity must be at least 1');

    if (!valid) return;

    try {
      if (isEdit) {
        const res = await updateCourse(course.course_id, data);
        setState({ courses: getState().courses.map((c) => (c.course_id === course.course_id ? { ...c, ...res.data } : c)) });
        showToast('Course updated', `${data.name} has been updated.`, 'success');
      } else {
        const res = await createCourse(data);
        setState({ courses: [...getState().courses, res.data] });
        showToast('Course added', `${data.name} has been added.`, 'success');
      }
      closeModal();
      renderCourses(document.getElementById('workspace'));
    } catch (err) {
      showToast('Error', err.message || 'Something went wrong', 'error');
    }
  });
}

function viewCourse(c) {
  if (!c) return;
  const available = c.max_capacity - c.current_enrollment;
  const pct = c.max_capacity ? Math.round((c.current_enrollment / c.max_capacity) * 100) : 0;
  const cls = capacityClass(c.current_enrollment, c.max_capacity);
  openModal(`
    <div class="modal-header">
      <h2 class="modal-title">Course Details</h2>
      <button class="modal-close" data-close aria-label="Close">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-body">
      <div style="margin-bottom:var(--space-5)">
        <div style="font-size:var(--text-lg);font-weight:var(--weight-semibold)">${esc(c.name)}</div>
        <div style="font-size:var(--text-sm);color:var(--color-text-secondary);margin-top:2px"><code class="cell-id">${esc(c.course_id)}</code></div>
      </div>
      <table class="db-info-table" style="width:100%">
        <tr><td>Department</td><td>${esc(c.department)}</td></tr>
        <tr><td>Instructor</td><td>${esc(c.instructor)}</td></tr>
        <tr><td>Credits</td><td>${c.credits}</td></tr>
        <tr><td>Semester</td><td>${esc(c.semester)}</td></tr>
        <tr><td>Enrollment</td><td>
          <div class="capacity-bar" style="max-width:200px">
            <div class="capacity-track"><div class="capacity-fill ${cls}" style="width:${pct}%"></div></div>
            <span class="capacity-text">${c.current_enrollment}/${c.max_capacity}</span>
          </div>
        </td></tr>
        <tr><td>Available seats</td><td><strong>${available}</strong> ${available === 0 ? '<span class="badge badge-error" style="margin-left:8px">Full</span>' : ''}</td></tr>
      </table>
    </div>
    <div class="modal-footer">
      <button class="btn btn-secondary" data-close>Close</button>
      <button class="btn btn-primary" id="viewEditCourse">Edit</button>
    </div>
  `);
  document.getElementById('viewEditCourse')?.addEventListener('click', () => {
    closeModal();
    openCourseForm(c);
  });
}

async function handleDelete(course, workspace) {
  if (!course) return;
  const ok = await confirmDialog({
    title: 'Delete Course',
    message: `Are you sure you want to delete "${course.name}"? This action cannot be undone.`,
    confirmLabel: 'Delete',
    danger: true,
  });
  if (!ok) return;
  try {
    await deleteCourse(course.course_id);
    setState({ courses: getState().courses.filter((c) => c.course_id !== course.course_id) });
    showToast('Course deleted', `${course.name} has been removed.`, 'success');
    renderCourses(workspace);
  } catch (err) {
    if (err.status === 409 && err.code === 'DELETE_RESTRICTED') {
      // The server kept the history and deactivated the course instead of deleting it
      const updated = err.details?.course;
      if (updated) {
        setState({ courses: getState().courses.map((c) => (c.course_id === course.course_id ? { ...c, ...updated } : c)) });
        renderCourses(workspace);
      }
      showToast('Course deactivated', `${course.name} has enrollment history, so it was deactivated instead of deleted.`, 'warning', 5000);
      return;
    }
    showToast('Error', err.message || 'Failed to delete', 'error');
  }
}
