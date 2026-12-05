/**
 * Enrollments Management
 */

import { getState, setState, setFilter, getFilter } from './state.js';
import {
  openModal, closeModal, confirmDialog, showToast, esc, formatDate,
  paginate, renderPagination, bindPagination,
} from './navigation.js';
import { createEnrollment, updateEnrollment, deleteEnrollment, refreshCourses } from './api.js';

export function renderEnrollments(workspace) {
  const state = getState();
  const filters = getFilter('enrollments');

  let filtered = [...state.enrollments];

  if (filters.search) {
    const q = filters.search.toLowerCase();
    filtered = filtered.filter(
      (e) =>
        (e.student_name || '').toLowerCase().includes(q) ||
        (e.course_name || '').toLowerCase().includes(q) ||
        (e.student_id || '').toLowerCase().includes(q) ||
        (e.course_id || '').toLowerCase().includes(q)
    );
  }
  if (filters.status) filtered = filtered.filter((e) => e.status === filters.status);
  if (filters.semester) filtered = filtered.filter((e) => e.semester === filters.semester);

  const [sortKey, sortDir] = (filters.sort || 'date-desc').split('-');
  filtered.sort((a, b) => {
    let av, bv;
    if (sortKey === 'date') { av = a.enrollment_date || ''; bv = b.enrollment_date || ''; }
    else if (sortKey === 'student') { av = (a.student_name || '').toLowerCase(); bv = (b.student_name || '').toLowerCase(); }
    else { av = (a.course_name || '').toLowerCase(); bv = (b.course_name || '').toLowerCase(); }
    if (av < bv) return sortDir === 'asc' ? -1 : 1;
    if (av > bv) return sortDir === 'asc' ? 1 : -1;
    return 0;
  });

  const semesters = [...new Set(state.enrollments.map((e) => e.semester))].sort();
  const pag = paginate(filtered, filters.page, state.pageSize);

  const statusBadge = (status) => {
    const map = { enrolled: 'badge-success', dropped: 'badge-error', completed: 'badge-info', failed: 'badge-error', pending: 'badge-warning' };
    return `<span class="badge ${map[status] || 'badge-neutral'}">${esc(status)}</span>`;
  };

  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="page-header">
        <div class="page-header-text">
          <h2>Enrollments</h2>
          <p>Manage student–course registrations, grades, and enrollment status at UBMA.</p>
        </div>
        <div class="page-header-actions">
          <button class="btn btn-primary" id="addEnrollmentBtn">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            New Enrollment
          </button>
        </div>
      </div>

      <div class="table-toolbar">
        <div class="table-search">
          <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          <input type="search" id="enrollSearch" placeholder="Search by student or course…" value="${esc(filters.search)}" aria-label="Search enrollments">
        </div>
        <select class="filter-select" id="statusFilter" aria-label="Filter by status">
          <option value="">All statuses</option>
          <option value="enrolled" ${filters.status === 'enrolled' ? 'selected' : ''}>Enrolled</option>
          <option value="dropped" ${filters.status === 'dropped' ? 'selected' : ''}>Dropped</option>
          <option value="completed" ${filters.status === 'completed' ? 'selected' : ''}>Completed</option>
          <option value="failed" ${filters.status === 'failed' ? 'selected' : ''}>Failed</option>
        </select>
        <select class="filter-select" id="enrollSemester" aria-label="Filter by semester">
          <option value="">All semesters</option>
          ${semesters.map((s) => `<option value="${esc(s)}" ${filters.semester === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}
        </select>
        <select class="filter-select" id="enrollSort" aria-label="Sort by">
          <option value="date-desc" ${filters.sort === 'date-desc' ? 'selected' : ''}>Newest first</option>
          <option value="date-asc" ${filters.sort === 'date-asc' ? 'selected' : ''}>Oldest first</option>
          <option value="student-asc" ${filters.sort === 'student-asc' ? 'selected' : ''}>Student A–Z</option>
          <option value="course-asc" ${filters.sort === 'course-asc' ? 'selected' : ''}>Course A–Z</option>
        </select>
      </div>

      ${
        pag.total === 0
          ? `<div class="panel"><div class="state-block">
              <div class="state-icon"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/></svg></div>
              <div class="state-title">No enrollments yet</div>
              <div class="state-message">Enrollments will appear here once students are registered in courses.</div>
              <button class="btn btn-primary" id="emptyAddEnroll">New Enrollment</button>
            </div></div>`
          : `<div class="table-wrapper">
            <table class="data-table" aria-label="Enrollments">
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Course</th>
                  <th>Semester</th>
                  <th>Date</th>
                  <th>Status</th>
                  <th>Grade</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pag.items
                  .map(
                    (e) => `
                  <tr data-id="${esc(e.enrollment_id)}">
                    <td>
                      <div class="cell-name">${esc(e.student_name)}</div>
                      <div class="cell-email">${esc(e.student_id)}</div>
                    </td>
                    <td>
                      <div class="cell-name">${esc(e.course_name)}</div>
                      <div class="cell-email">${esc(e.course_id)}</div>
                    </td>
                    <td>${esc(e.semester)}</td>
                    <td>${formatDate(e.enrollment_date)}</td>
                    <td>${statusBadge(e.status)}</td>
                    <td>${e.grade != null ? `<strong>${e.grade}</strong>` : '—'}</td>
                    <td>
                      <div class="table-actions">
                        <button class="btn-icon" data-action="edit" title="Edit" aria-label="Edit enrollment">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                        </button>
                        ${
                          e.status === 'enrolled'
                            ? `<button class="btn-icon danger" data-action="drop" title="Cancel enrollment" aria-label="Cancel enrollment">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
                        </button>`
                            : ''
                        }
                      </div>
                    </td>
                  </tr>
                `
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
          ${renderPagination(pag)}`
      }
    </div>
  `;

  let searchTimer;
  workspace.querySelector('#enrollSearch')?.addEventListener('input', (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      setFilter('enrollments', 'search', e.target.value.trim());
      renderEnrollments(workspace);
    }, 250);
  });
  workspace.querySelector('#statusFilter')?.addEventListener('change', (e) => {
    setFilter('enrollments', 'status', e.target.value);
    renderEnrollments(workspace);
  });
  workspace.querySelector('#enrollSemester')?.addEventListener('change', (e) => {
    setFilter('enrollments', 'semester', e.target.value);
    renderEnrollments(workspace);
  });
  workspace.querySelector('#enrollSort')?.addEventListener('change', (e) => {
    setFilter('enrollments', 'sort', e.target.value);
    renderEnrollments(workspace);
  });
  workspace.querySelector('#addEnrollmentBtn')?.addEventListener('click', () => openEnrollmentForm());
  workspace.querySelector('#emptyAddEnroll')?.addEventListener('click', () => openEnrollmentForm());

  bindPagination(workspace, (page) => {
    setFilter('enrollments', 'page', page);
    renderEnrollments(workspace);
  });

  workspace.querySelectorAll('tr[data-id]').forEach((row) => {
    const id = row.dataset.id;
    const enrollment = state.enrollments.find((e) => e.enrollment_id === id);
    row.querySelector('[data-action="edit"]')?.addEventListener('click', () => openEnrollmentForm(enrollment));
    row.querySelector('[data-action="drop"]')?.addEventListener('click', () => handleDrop(enrollment, workspace));
  });
}

function openEnrollmentForm(enrollment = null) {
  const isEdit = !!enrollment;
  const { students, courses } = getState();
  const activeStudents = students.filter((s) => s.is_active);

  openModal(
    `
    <div class="modal-header">
      <h2 class="modal-title">${isEdit ? 'Edit Enrollment' : 'New Enrollment'}</h2>
      <button class="modal-close" data-close aria-label="Close">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-body">
      <form id="enrollmentForm" novalidate>
        <div class="form-group">
          <label class="form-label" for="enrollStudent">Student <span class="required">*</span></label>
          <select class="form-select" id="enrollStudent" name="student_id" required ${isEdit ? 'disabled' : ''}>
            <option value="">Select student</option>
            ${activeStudents
              .map(
                (s) =>
                  `<option value="${esc(s.student_id)}" ${enrollment?.student_id === s.student_id ? 'selected' : ''}>${esc(s.first_name)} ${esc(s.last_name)} (${esc(s.student_id)})</option>`
              )
              .join('')}
          </select>
          <div class="form-error" id="err-enrollStudent" hidden></div>
        </div>
        <div class="form-group">
          <label class="form-label" for="enrollCourse">Course <span class="required">*</span></label>
          <select class="form-select" id="enrollCourse" name="course_id" required ${isEdit ? 'disabled' : ''}>
            <option value="">Select course</option>
            ${courses
              .map((c) => {
                const seats = c.max_capacity - c.current_enrollment;
                const closed = c.is_active === false && enrollment?.course_id !== c.course_id;
                const full = (seats <= 0 && enrollment?.course_id !== c.course_id) || closed;
                return `<option value="${esc(c.course_id)}" ${enrollment?.course_id === c.course_id ? 'selected' : ''} ${full ? 'disabled' : ''}>${esc(c.name)} (${esc(c.course_id)}) — ${closed ? 'Closed' : full ? 'Full' : seats + ' seats'}</option>`;
              })
              .join('')}
          </select>
          <div class="form-error" id="err-enrollCourse" hidden></div>
          <div class="form-hint" id="capacityHint"></div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="enrollSemester">Semester <span class="required">*</span></label>
            <input class="form-input" id="enrollSemester" name="semester" required value="${esc(enrollment?.semester || 'Fall 2024')}">
            <div class="form-error" id="err-enrollSemester" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="enrollStatus">Status</label>
            <select class="form-select" id="enrollStatus" name="status">
              <option value="enrolled" ${!enrollment || enrollment.status === 'enrolled' ? 'selected' : ''}>Enrolled</option>
              <option value="dropped" ${enrollment?.status === 'dropped' ? 'selected' : ''}>Dropped</option>
              <option value="completed" ${enrollment?.status === 'completed' ? 'selected' : ''}>Completed</option>
              <option value="failed" ${enrollment?.status === 'failed' ? 'selected' : ''}>Failed</option>
            </select>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="enrollGrade">Grade (optional)</label>
          <input class="form-input" id="enrollGrade" name="grade" type="number" min="0" max="20" step="0.5" value="${enrollment?.grade != null ? enrollment.grade : ''}" placeholder="0 – 20">
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? 'Save Changes' : 'Enroll'}</button>
        </div>
      </form>
    </div>
  `,
    { size: 'modal-lg' }
  );

  // Capacity warning
  const courseSelect = document.getElementById('enrollCourse');
  const hint = document.getElementById('capacityHint');
  courseSelect?.addEventListener('change', () => {
    const course = courses.find((c) => c.course_id === courseSelect.value);
    if (course) {
      const seats = course.max_capacity - course.current_enrollment;
      if (seats <= 3 && seats > 0) {
        hint.textContent = `Warning: only ${seats} seat${seats !== 1 ? 's' : ''} remaining.`;
        hint.style.color = 'var(--color-warning)';
      } else if (seats <= 0) {
        hint.textContent = 'This course is at full capacity.';
        hint.style.color = 'var(--color-error)';
      } else {
        hint.textContent = `${seats} seats available.`;
        hint.style.color = 'var(--color-text-muted)';
      }
    } else {
      hint.textContent = '';
    }
  });

  document.getElementById('enrollmentForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const studentId = form.student_id.value;
    const courseId = form.course_id.value;
    const student = students.find((s) => s.student_id === studentId);
    const course = courses.find((c) => c.course_id === courseId);

    let valid = true;
    const setErr = (id, msg) => {
      const el = document.getElementById(`err-${id}`);
      const input = document.getElementById(id);
      if (msg) { el.textContent = msg; el.hidden = false; input?.classList.add('error'); valid = false; }
      else { el.hidden = true; input?.classList.remove('error'); }
    };

    setErr('enrollStudent', studentId ? '' : 'Student is required');
    setErr('enrollCourse', courseId ? '' : 'Course is required');
    setErr('enrollSemester', form.semester.value.trim() ? '' : 'Semester is required');

    // Duplicate check
    if (!isEdit && studentId && courseId) {
      const dup = getState().enrollments.find(
        (en) => en.student_id === studentId && en.course_id === courseId && en.status === 'enrolled'
      );
      if (dup) {
        setErr('enrollCourse', 'Student is already enrolled in this course');
      }
    }

    // Capacity check
    if (!isEdit && course && course.current_enrollment >= course.max_capacity) {
      setErr('enrollCourse', 'Course is at full capacity');
    }

    if (!valid) return;

    const data = {
      student_id: studentId,
      student_name: student ? `${student.first_name} ${student.last_name}` : '',
      course_id: courseId,
      course_name: course?.name || '',
      semester: form.semester.value.trim(),
      academic_year: student?.academic_year || 1,
      enrollment_date: enrollment?.enrollment_date || new Date().toISOString().slice(0, 10),
      status: form.status.value,
      grade: form.grade.value !== '' ? parseFloat(form.grade.value) : null,
    };

    try {
      if (isEdit) {
        const res = await updateEnrollment(enrollment.enrollment_id, data);
        setState({
          enrollments: getState().enrollments.map((en) =>
            en.enrollment_id === enrollment.enrollment_id ? { ...en, ...res.data } : en
          ),
        });
        await refreshCourses(); // a status change may free or take a seat
        showToast('Enrollment updated', 'Changes have been saved.', 'success');
      } else {
        const res = await createEnrollment(data);
        setState({ enrollments: [...getState().enrollments, res.data] });
        await refreshCourses(); // seat counters are maintained by the server
        showToast('Enrollment created', `${data.student_name} enrolled in ${data.course_name}.`, 'success');
      }
      closeModal();
      renderEnrollments(document.getElementById('workspace'));
    } catch (err) {
      showToast('Error', err.message || 'Something went wrong', 'error');
    }
  });
}

async function handleDrop(enrollment, workspace) {
  if (!enrollment) return;
  const ok = await confirmDialog({
    title: 'Cancel Enrollment',
    message: `Cancel ${enrollment.student_name}'s enrollment in ${enrollment.course_name}?`,
    confirmLabel: 'Cancel Enrollment',
    danger: true,
  });
  if (!ok) return;
  try {
    const res = await updateEnrollment(enrollment.enrollment_id, { status: 'dropped' });
    setState({
      enrollments: getState().enrollments.map((e) =>
        e.enrollment_id === enrollment.enrollment_id ? { ...e, ...res.data } : e
      ),
    });
    await refreshCourses();
    showToast('Enrollment cancelled', 'Status updated to dropped.', 'success');
    renderEnrollments(workspace);
  } catch (err) {
    showToast('Error', err.message || 'Failed to update', 'error');
  }
}
