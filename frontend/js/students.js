/**
 * Students Management
 */

import { getState, setState, setFilter, getFilter, DEPARTMENTS } from './state.js';
import {
  openModal, closeModal, confirmDialog, showToast, esc, formatDate,
  paginate, renderPagination, bindPagination, initials,
} from './navigation.js';
import { createStudent, updateStudent, deleteStudent } from './api.js';

export function renderStudents(workspace) {
  const state = getState();
  const filters = getFilter('students');

  let filtered = [...state.students];

  if (filters.search) {
    const q = filters.search.toLowerCase();
    filtered = filtered.filter(
      (s) =>
        s.first_name.toLowerCase().includes(q) ||
        s.last_name.toLowerCase().includes(q) ||
        s.email.toLowerCase().includes(q) ||
        s.student_id.toLowerCase().includes(q)
    );
  }
  if (filters.department) filtered = filtered.filter((s) => s.department === filters.department);
  if (filters.year) filtered = filtered.filter((s) => s.academic_year === parseInt(filters.year, 10));

  const [sortKey, sortDir] = (filters.sort || 'name-asc').split('-');
  filtered.sort((a, b) => {
    let av, bv;
    if (sortKey === 'name') {
      av = `${a.last_name} ${a.first_name}`.toLowerCase();
      bv = `${b.last_name} ${b.first_name}`.toLowerCase();
    } else if (sortKey === 'gpa') {
      av = a.gpa || 0;
      bv = b.gpa || 0;
    } else if (sortKey === 'year') {
      av = a.academic_year;
      bv = b.academic_year;
    } else {
      av = a.student_id;
      bv = b.student_id;
    }
    if (av < bv) return sortDir === 'asc' ? -1 : 1;
    if (av > bv) return sortDir === 'asc' ? 1 : -1;
    return 0;
  });

  const pag = paginate(filtered, filters.page, state.pageSize);

  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="page-header">
        <div class="page-header-text">
          <h2>Students</h2>
          <p>Manage UBMA student records, academic standing, and departmental assignments.</p>
        </div>
        <div class="page-header-actions">
          <button class="btn btn-primary" id="addStudentBtn">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            Add Student
          </button>
        </div>
      </div>

      <div class="table-toolbar">
        <div class="table-search">
          <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          <input type="search" id="studentSearch" placeholder="Search by name, ID, or email…" value="${esc(filters.search)}" aria-label="Search students">
        </div>
        <select class="filter-select" id="deptFilter" aria-label="Filter by department">
          <option value="">All departments</option>
          ${DEPARTMENTS.map((d) => `<option value="${esc(d)}" ${filters.department === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
        </select>
        <select class="filter-select" id="yearFilter" aria-label="Filter by academic year">
          <option value="">All years</option>
          ${[1, 2, 3, 4, 5].map((y) => `<option value="${y}" ${filters.year === String(y) ? 'selected' : ''}>Year ${y}</option>`).join('')}
        </select>
        <select class="filter-select" id="sortFilter" aria-label="Sort by">
          <option value="name-asc" ${filters.sort === 'name-asc' ? 'selected' : ''}>Name A–Z</option>
          <option value="name-desc" ${filters.sort === 'name-desc' ? 'selected' : ''}>Name Z–A</option>
          <option value="gpa-desc" ${filters.sort === 'gpa-desc' ? 'selected' : ''}>GPA High–Low</option>
          <option value="gpa-asc" ${filters.sort === 'gpa-asc' ? 'selected' : ''}>GPA Low–High</option>
          <option value="year-asc" ${filters.sort === 'year-asc' ? 'selected' : ''}>Year ascending</option>
          <option value="year-desc" ${filters.sort === 'year-desc' ? 'selected' : ''}>Year descending</option>
        </select>
      </div>

      ${
        pag.total === 0
          ? `<div class="panel"><div class="state-block">
              <div class="state-icon">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>
              </div>
              <div class="state-title">No students yet</div>
              <div class="state-message">Students added to your university will appear here. Use Add Student to create the first record.</div>
              <button class="btn btn-primary" id="emptyAddBtn">Add Student</button>
            </div></div>`
          : `<div class="table-wrapper">
            <table class="data-table" aria-label="Students">
              <thead>
                <tr>
                  <th>Student ID</th>
                  <th>Name</th>
                  <th>Department</th>
                  <th>Year</th>
                  <th>GPA</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pag.items
                  .map(
                    (s) => `
                  <tr data-id="${esc(s.student_id)}">
                    <td><span class="cell-id">${esc(s.student_id)}</span></td>
                    <td>
                      <div class="cell-name">${esc(s.first_name)} ${esc(s.last_name)}</div>
                      <div class="cell-email">${esc(s.email)}</div>
                    </td>
                    <td><span class="badge badge-indigo">${esc(s.department)}</span></td>
                    <td>${s.academic_year}</td>
                    <td><strong>${s.gpa != null ? s.gpa.toFixed(2) : '—'}</strong></td>
                    <td>${s.is_active ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-neutral">Inactive</span>'}</td>
                    <td>
                      <div class="table-actions">
                        <button class="btn-icon" data-action="view" title="View details" aria-label="View ${esc(s.first_name)}">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                        </button>
                        <button class="btn-icon" data-action="edit" title="Edit" aria-label="Edit ${esc(s.first_name)}">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                        </button>
                        <button class="btn-icon danger" data-action="delete" title="Delete" aria-label="Delete ${esc(s.first_name)}">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                        </button>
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

  // Event bindings
  const searchInput = workspace.querySelector('#studentSearch');
  let searchTimer;
  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      setFilter('students', 'search', searchInput.value.trim());
      renderStudents(workspace);
    }, 250);
  });

  workspace.querySelector('#deptFilter')?.addEventListener('change', (e) => {
    setFilter('students', 'department', e.target.value);
    renderStudents(workspace);
  });
  workspace.querySelector('#yearFilter')?.addEventListener('change', (e) => {
    setFilter('students', 'year', e.target.value);
    renderStudents(workspace);
  });
  workspace.querySelector('#sortFilter')?.addEventListener('change', (e) => {
    setFilter('students', 'sort', e.target.value);
    renderStudents(workspace);
  });

  workspace.querySelector('#addStudentBtn')?.addEventListener('click', () => openStudentForm());
  workspace.querySelector('#emptyAddBtn')?.addEventListener('click', () => openStudentForm());

  bindPagination(workspace, (page) => {
    setFilter('students', 'page', page);
    renderStudents(workspace);
  });

  workspace.querySelectorAll('tr[data-id]').forEach((row) => {
    const id = row.dataset.id;
    const student = state.students.find((s) => s.student_id === id);
    row.querySelector('[data-action="view"]')?.addEventListener('click', () => viewStudent(student));
    row.querySelector('[data-action="edit"]')?.addEventListener('click', () => openStudentForm(student));
    row.querySelector('[data-action="delete"]')?.addEventListener('click', () => handleDelete(student, workspace));
  });
}

function openStudentForm(student = null) {
  const isEdit = !!student;
  openModal(
    `
    <div class="modal-header">
      <h2 class="modal-title">${isEdit ? 'Edit Student' : 'Add Student'}</h2>
      <button class="modal-close" data-close aria-label="Close">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-body">
      <form id="studentForm" novalidate>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="firstName">First name <span class="required">*</span></label>
            <input class="form-input" id="firstName" name="first_name" required value="${esc(student?.first_name || '')}" autocomplete="given-name">
            <div class="form-error" id="err-firstName" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="lastName">Last name <span class="required">*</span></label>
            <input class="form-input" id="lastName" name="last_name" required value="${esc(student?.last_name || '')}" autocomplete="family-name">
            <div class="form-error" id="err-lastName" hidden></div>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="email">Email <span class="required">*</span></label>
          <input class="form-input" id="email" name="email" type="email" required value="${esc(student?.email || '')}" autocomplete="email">
          <div class="form-error" id="err-email" hidden></div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="dateOfBirth">Date of birth <span class="required">*</span></label>
            <input class="form-input" id="dateOfBirth" name="date_of_birth" type="date" required value="${esc(student?.date_of_birth || '')}">
            <div class="form-error" id="err-dateOfBirth" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="gender">Gender</label>
            <select class="form-select" id="gender" name="gender">
              <option value="">Not specified</option>
              ${['male', 'female', 'other'].map((g) => `<option value="${g}" ${student?.gender === g ? 'selected' : ''}>${g[0].toUpperCase() + g.slice(1)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="department">Department <span class="required">*</span></label>
            <select class="form-select" id="department" name="department" required>
              <option value="">Select department</option>
              ${DEPARTMENTS.map((d) => `<option value="${esc(d)}" ${student?.department === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
            </select>
            <div class="form-error" id="err-department" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="academicYear">Academic year <span class="required">*</span></label>
            <select class="form-select" id="academicYear" name="academic_year" required>
              <option value="">Select year</option>
              ${[1, 2, 3, 4, 5].map((y) => `<option value="${y}" ${student?.academic_year === y ? 'selected' : ''}>Year ${y}</option>`).join('')}
            </select>
            <div class="form-error" id="err-academicYear" hidden></div>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="gpa">GPA</label>
            <input class="form-input" id="gpa" name="gpa" type="number" min="0" max="4" step="0.01" value="${student?.gpa != null ? student.gpa : ''}" placeholder="0.00 – 4.00">
            <div class="form-error" id="err-gpa" hidden></div>
          </div>
          <div class="form-group">
            <label class="form-label" for="enrollmentDate">Enrollment date</label>
            <input class="form-input" id="enrollmentDate" name="enrollment_date" type="date" value="${student?.enrollment_date || new Date().toISOString().slice(0, 10)}">
          </div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? 'Save Changes' : 'Add Student'}</button>
        </div>
      </form>
    </div>
  `,
    { size: 'modal-lg' }
  );

  document.getElementById('studentForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const data = {
      first_name: form.first_name.value.trim(),
      last_name: form.last_name.value.trim(),
      email: form.email.value.trim().toLowerCase(),
      date_of_birth: form.date_of_birth.value,
      gender: form.gender.value || null,
      department: form.department.value,
      academic_year: parseInt(form.academic_year.value, 10),
      gpa: form.gpa.value !== '' ? parseFloat(form.gpa.value) : null,
      enrollment_date: form.enrollment_date.value,
      is_active: student ? student.is_active !== false : true,
    };

    // Validation
    let valid = true;
    const setErr = (id, msg) => {
      const el = document.getElementById(`err-${id}`);
      const input = document.getElementById(id);
      if (msg) {
        el.textContent = msg;
        el.hidden = false;
        input?.classList.add('error');
        valid = false;
      } else {
        el.hidden = true;
        input?.classList.remove('error');
      }
    };

    setErr('firstName', data.first_name ? '' : 'First name is required');
    setErr('lastName', data.last_name ? '' : 'Last name is required');
    setErr('email', !data.email ? 'Email is required' : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email) ? 'Invalid email format' : '');
    setErr('dateOfBirth', data.date_of_birth ? '' : 'Date of birth is required');
    setErr('department', data.department ? '' : 'Department is required');
    setErr('academicYear', data.academic_year ? '' : 'Academic year is required');
    if (data.gpa != null && (data.gpa < 0 || data.gpa > 4)) setErr('gpa', 'GPA must be between 0.00 and 4.00');
    else setErr('gpa', '');

    if (!valid) return;

    try {
      if (isEdit) {
        const res = await updateStudent(student.student_id, data);
        const students = getState().students.map((s) =>
          s.student_id === student.student_id ? { ...s, ...res.data } : s
        );
        setState({ students });
        showToast('Student updated', `${data.first_name} ${data.last_name} has been updated.`, 'success');
      } else {
        const res = await createStudent(data);
        setState({ students: [...getState().students, res.data] });
        showToast('Student added', `${data.first_name} ${data.last_name} has been added.`, 'success');
      }
      closeModal();
      const workspace = document.getElementById('workspace');
      renderStudents(workspace);
    } catch (err) {
      showToast('Error', err.message || 'Something went wrong', 'error');
    }
  });
}

function viewStudent(s) {
  if (!s) return;
  openModal(`
    <div class="modal-header">
      <h2 class="modal-title">Student Details</h2>
      <button class="modal-close" data-close aria-label="Close">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <div class="modal-body">
      <div style="display:flex;align-items:center;gap:var(--space-4);margin-bottom:var(--space-5)">
        <div class="user-avatar" style="width:56px;height:56px;font-size:var(--text-lg)">${esc(initials(s.first_name, s.last_name))}</div>
        <div>
          <div style="font-size:var(--text-lg);font-weight:var(--weight-semibold)">${esc(s.first_name)} ${esc(s.last_name)}</div>
          <div style="font-size:var(--text-sm);color:var(--color-text-secondary)">${esc(s.email)}</div>
        </div>
      </div>
      <table class="db-info-table" style="width:100%">
        <tr><td>Student ID</td><td><code class="cell-id">${esc(s.student_id)}</code></td></tr>
        <tr><td>Department</td><td>${esc(s.department)}</td></tr>
        <tr><td>Academic Year</td><td>Year ${s.academic_year}</td></tr>
        <tr><td>GPA</td><td><strong>${s.gpa != null ? s.gpa.toFixed(2) : '—'}</strong></td></tr>
        <tr><td>Enrollment Date</td><td>${formatDate(s.enrollment_date)}</td></tr>
        <tr><td>Status</td><td>${s.is_active ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-neutral">Inactive</span>'}</td></tr>
      </table>
    </div>
    <div class="modal-footer">
      <button class="btn btn-secondary" data-close>Close</button>
      <button class="btn btn-primary" id="viewEditBtn">Edit</button>
    </div>
  `);
  document.getElementById('viewEditBtn')?.addEventListener('click', () => {
    closeModal();
    openStudentForm(s);
  });
}

async function handleDelete(student, workspace) {
  if (!student) return;
  const ok = await confirmDialog({
    title: 'Delete Student',
    message: `Are you sure you want to delete ${student.first_name} ${student.last_name}? This action cannot be undone.`,
    confirmLabel: 'Delete',
    danger: true,
  });
  if (!ok) return;
  try {
    await deleteStudent(student.student_id);
    setState({ students: getState().students.filter((s) => s.student_id !== student.student_id) });
    showToast('Student deleted', `${student.first_name} ${student.last_name} has been removed.`, 'success');
    renderStudents(workspace);
  } catch (err) {
    if (err.status === 409 && err.code === 'DELETE_RESTRICTED') {
      // Restrict-then-deactivate policy: offer to keep the history and deactivate instead
      const deactivate = await confirmDialog({
        title: 'Cannot delete this student',
        message: `${student.first_name} ${student.last_name} has enrollment history. Deactivate the student instead? Records are kept.`,
        confirmLabel: 'Deactivate',
        danger: false,
      });
      if (!deactivate) return;
      try {
        const res = await updateStudent(student.student_id, { is_active: false });
        setState({
          students: getState().students.map((s) => (s.student_id === student.student_id ? { ...s, ...res.data } : s)),
        });
        showToast('Student deactivated', `${student.first_name} ${student.last_name} is now inactive.`, 'success');
        renderStudents(workspace);
      } catch (err2) {
        showToast('Error', err2.message || 'Failed to deactivate', 'error');
      }
      return;
    }
    showToast('Error', err.message || 'Failed to delete', 'error');
  }
}
