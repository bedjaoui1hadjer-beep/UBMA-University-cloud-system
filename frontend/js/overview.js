/**
 * Overview Dashboard — real data only
 */

import { getState } from './state.js';
import { navigateTo, esc, formatDate, initials } from './navigation.js';

export function renderOverview(workspace) {
  const { students, courses, enrollments, backendOnline, studentsLoading } = getState();
  const activeStudents = students.filter((s) => s.is_active !== false);
  const activeEnrollments = enrollments.filter((e) => e.status === 'enrolled');

  const avgGpa = activeStudents.length
    ? (activeStudents.reduce((sum, s) => sum + (Number(s.gpa) || 0), 0) / activeStudents.filter((s) => s.gpa != null).length || 0)
    : null;
  const avgGpaDisplay = avgGpa != null && !Number.isNaN(avgGpa) && activeStudents.some((s) => s.gpa != null)
    ? avgGpa.toFixed(2)
    : '—';

  const deptCounts = {};
  activeStudents.forEach((s) => {
    if (s.department) deptCounts[s.department] = (deptCounts[s.department] || 0) + 1;
  });
  const maxDept = Math.max(...Object.values(deptCounts), 1);
  const totalDeptStudents = Object.values(deptCounts).reduce((a, b) => a + b, 0) || 1;
  const chartColors = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)', 'var(--chart-6)'];

  const recentStudents = [...students]
    .sort((a, b) => String(b.enrollment_date || '').localeCompare(String(a.enrollment_date || '')))
    .slice(0, 5);

  const popularCourses = [...courses]
    .sort((a, b) => (b.current_enrollment || 0) - (a.current_enrollment || 0))
    .slice(0, 5);
  const maxEnroll = Math.max(...popularCourses.map((c) => c.current_enrollment || 0), 1);

  // Enrollment by semester from real data (not fabricated months)
  const semCounts = {};
  activeEnrollments.forEach((e) => {
    if (e.semester) semCounts[e.semester] = (semCounts[e.semester] || 0) + 1;
  });
  const maxSem = Math.max(...Object.values(semCounts), 1);

  const today = new Date().toLocaleDateString('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });

  const offline = backendOnline === false;
  const empty = !offline && students.length === 0 && courses.length === 0;

  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="welcome-banner">
        <div class="welcome-text">
          <h2>Welcome back, Admin</h2>
          <p>Here's what's happening across your university today.</p>
        </div>
        <div class="welcome-date">${esc(today)}</div>
      </div>

      ${
        offline
          ? `<div class="panel notice-warn" style="margin-bottom:var(--space-5)">
              <div class="panel-body" style="display:flex;gap:var(--space-3);align-items:flex-start">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0;margin-top:2px"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                <div>
                  <div class="notice-title" style="font-weight:600;font-size:var(--text-sm)">Backend unavailable</div>
                  <div style="font-size:var(--text-xs);color:var(--color-text-secondary);margin-top:4px">Live metrics cannot be retrieved. Start the API server to load real data. No sample records are shown.</div>
                </div>
              </div>
            </div>`
          : ''
      }

      <div class="metrics-row">
        <div class="metric-card">
          <div class="metric-icon t1">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
          </div>
          <div class="metric-label">Total Students</div>
          <div class="metric-value">${studentsLoading ? '…' : activeStudents.length}</div>
          <div class="metric-change neutral">${offline ? 'Unavailable' : 'Active records'}</div>
        </div>
        <div class="metric-card">
          <div class="metric-icon t2">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
          </div>
          <div class="metric-label">Total Courses</div>
          <div class="metric-value">${studentsLoading ? '…' : courses.length}</div>
          <div class="metric-change neutral">${offline ? 'Unavailable' : 'Course offerings'}</div>
        </div>
        <div class="metric-card">
          <div class="metric-icon t3">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M9 14l2 2 4-4"/></svg>
          </div>
          <div class="metric-label">Enrollments</div>
          <div class="metric-value">${studentsLoading ? '…' : activeEnrollments.length}</div>
          <div class="metric-change neutral">${offline ? 'Unavailable' : 'Active enrollments'}</div>
        </div>
        <div class="metric-card">
          <div class="metric-icon t4">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
          </div>
          <div class="metric-label">Average GPA</div>
          <div class="metric-value">${studentsLoading ? '…' : avgGpaDisplay}</div>
          <div class="metric-change neutral">Out of 4.00</div>
        </div>
      </div>

      <div class="dashboard-grid">
        <div class="panel">
          <div class="panel-header">
            <div>
              <div class="panel-title">Students by Department</div>
              <div class="panel-subtitle">From live student records</div>
            </div>
          </div>
          <div class="panel-body">
            ${
              Object.keys(deptCounts).length === 0
                ? `<div class="state-block" style="padding:var(--space-8)"><div class="state-title">No data yet</div><div class="state-message">Department distribution appears when students are added.</div></div>`
                : `<div class="hbar-list">
                    ${Object.entries(deptCounts)
                      .sort((a, b) => b[1] - a[1])
                      .map(
                        ([dept, count], i) => `
                      <div class="hbar-item" tabindex="0" data-tip="${esc(dept)} · ${count} student${count !== 1 ? 's' : ''} (${Math.round((count / totalDeptStudents) * 100)}%)">
                        <div class="hbar-label" title="${esc(dept)}">${esc(dept)}</div>
                        <div class="hbar-track"><div class="hbar-fill" style="width:${(count / maxDept) * 100}%;background:${chartColors[i % chartColors.length]}"></div></div>
                        <div class="hbar-value">${count}</div>
                      </div>`
                      )
                      .join('')}
                  </div>`
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <div>
              <div class="panel-title">Enrollment by Semester</div>
              <div class="panel-subtitle">Active enrollments grouped by term</div>
            </div>
          </div>
          <div class="panel-body">
            ${
              Object.keys(semCounts).length === 0
                ? `<div class="state-block" style="padding:var(--space-8)"><div class="state-title">No enrollments yet</div><div class="state-message">Semester trends appear when enrollments exist.</div></div>`
                : `<div class="chart-bars">
                    ${Object.entries(semCounts)
                      .map(
                        ([sem, count]) => `
                      <div class="chart-bar-group" tabindex="0" data-tip="${esc(sem)} · ${count} active enrollment${count !== 1 ? 's' : ''}">
                        <div class="chart-bar-value">${count}</div>
                        <div class="chart-bar" style="height:${(count / maxSem) * 100}%"></div>
                        <div class="chart-bar-label">${esc(sem)}</div>
                      </div>`
                      )
                      .join('')}
                  </div>`
            }
          </div>
        </div>
      </div>

      <div class="dashboard-bottom">
        <div class="panel">
          <div class="panel-header">
            <div>
              <div class="panel-title">Recently Added Students</div>
              <div class="panel-subtitle">Latest enrollment dates</div>
            </div>
            <button class="btn btn-ghost btn-sm" data-goto="students">View all</button>
          </div>
          <div class="panel-body no-pad">
            ${
              recentStudents.length === 0
                ? `<div class="state-block" style="padding:var(--space-8)"><div class="state-title">No students yet</div><div class="state-message">Students added to your university will appear here.</div></div>`
                : `<div class="activity-list">
                    ${recentStudents
                      .map(
                        (s) => `
                      <div class="activity-item">
                        <div class="activity-avatar">${esc(initials(s.first_name, s.last_name))}</div>
                        <div class="activity-info">
                          <div class="activity-name">${esc(s.first_name || '')} ${esc(s.last_name || '')}</div>
                          <div class="activity-meta">${esc(s.department || '—')} · Year ${s.academic_year ?? '—'}</div>
                        </div>
                        <div class="activity-extra">${formatDate(s.enrollment_date)}</div>
                      </div>`
                      )
                      .join('')}
                  </div>`
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <div>
              <div class="panel-title">Popular Courses</div>
              <div class="panel-subtitle">Highest current enrollment</div>
            </div>
            <button class="btn btn-ghost btn-sm" data-goto="courses">View all</button>
          </div>
          <div class="panel-body">
            ${
              popularCourses.length === 0
                ? `<div class="state-block" style="padding:var(--space-8)"><div class="state-title">No courses yet</div><div class="state-message">Course popularity appears when courses are added.</div></div>`
                : `<div class="hbar-list">
                    ${popularCourses
                      .map(
                        (c) => `
                      <div class="hbar-item" tabindex="0" data-tip="${esc(c.name)} · ${c.current_enrollment || 0} enrolled">
                        <div class="hbar-label" title="${esc(c.name)}">${esc(c.name)}</div>
                        <div class="hbar-track"><div class="hbar-fill" style="width:${((c.current_enrollment || 0) / maxEnroll) * 100}%;background:var(--chart-3)"></div></div>
                        <div class="hbar-value">${c.current_enrollment || 0}</div>
                      </div>`
                      )
                      .join('')}
                  </div>`
            }
          </div>
        </div>
      </div>

      <div class="quick-bar">
        <div class="quick-bar-title">Quick Actions</div>
        <div class="quick-actions">
              <button class="btn btn-primary" data-goto="students">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                Add Student
              </button>
              <button class="btn btn-secondary" data-goto="courses">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                Add Course
              </button>
              <button class="btn btn-secondary" data-goto="enrollments">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                New Enrollment
              </button>
              <button class="btn btn-ghost" data-goto="analytics">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 20V10"/><path d="M12 20V4"/><path d="M6 20v-6"/></svg>
                View Analytics
              </button>
            </div>
      </div>
    </div>
  `;

  workspace.querySelectorAll('[data-goto]').forEach((btn) => {
    btn.addEventListener('click', () => navigateTo(btn.dataset.goto));
  });
}