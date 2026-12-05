/**
 * Analytics — computed only from live state (backend data)
 */

import { getState } from './state.js';
import { esc } from './navigation.js';
import { fetchAnalytics } from './api.js';

export async function renderAnalytics(workspace) {
  const { backendOnline } = getState();
  let offline = backendOnline === false;

  // All figures come from MongoDB aggregation pipelines on the server (GET /api/analytics).
  let a = null;
  let loadError = null;
  try {
    a = (await fetchAnalytics())?.data ?? null;
  } catch (err) {
    offline = true;
    loadError = err.message;
  }

  const deptCounts = {};
  (a?.students_per_department || []).forEach((r) => { deptCounts[r.department] = r.student_count; });
  const maxDept = Math.max(...Object.values(deptCounts), 1);

  const deptGpa = {};
  (a?.average_gpa_per_department || []).forEach((r) => { deptGpa[r.department] = r.average_gpa; });

  const semCounts = {};
  (a?.active_enrollments_by_term || []).forEach((r) => { semCounts[r.label] = r.count; });
  const maxSem = Math.max(...Object.values(semCounts), 1);

  const popular = (a?.course_popularity || []).map((c) => ({ name: c.course_name, current_enrollment: c.enrollment_count }));
  const maxPop = Math.max(...popular.map((c) => c.current_enrollment || 0), 1);

  const multiCourse = a?.multi_course_students || 0;

  const utilization = (a?.capacity_utilization || []).map((c) => ({
    name: c.course_name,
    pct: c.utilization_percent,
    current: c.enrolled_count,
    max: c.maximum_capacity,
  }));
  const courses = utilization;
  const avgUtil = a?.average_capacity_utilization || 0;

  const chartColors = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)', 'var(--chart-6)'];

  const emptyBlock = (title, msg) =>
    `<div class="state-block" style="padding:var(--space-8)"><div class="state-title">${esc(title)}</div><div class="state-message">${esc(msg)}</div></div>`;

  workspace.innerHTML = `
    <div class="workspace-inner">
      <div class="page-header">
        <div class="page-header-text">
          <h2>Analytics</h2>
          <p>Computed by MongoDB aggregation pipelines on live data. No illustrative datasets.</p>
        </div>
      </div>

      ${
        offline
          ? `<div class="panel" style="margin-bottom:var(--space-5);border-color:var(--color-error-border);background:var(--color-error-bg)">
              <div class="panel-body" style="font-size:var(--text-sm);color:#FCA5A5">Backend unavailable — analytics cannot be computed from live data.${loadError ? ' ' + esc(loadError) : ''}</div>
            </div>`
          : ''
      }

      <div class="metrics-row" style="grid-template-columns:repeat(3,1fr)">
        <div class="metric-card">
          <div class="metric-label">Multi-course Students</div>
          <div class="metric-value">${multiCourse}</div>
          <div class="metric-change neutral">Enrolled in 2+ courses</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">Avg Capacity Utilization</div>
          <div class="metric-value">${courses.length ? avgUtil + '%' : '—'}</div>
          <div class="metric-change neutral">Across all courses</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">Departments</div>
          <div class="metric-value">${Object.keys(deptCounts).length}</div>
          <div class="metric-change neutral">With active students</div>
        </div>
      </div>

      <div class="dashboard-grid">
        <div class="panel">
          <div class="panel-header"><div><div class="panel-title">Students by Department</div><div class="panel-subtitle">Active student distribution</div></div></div>
          <div class="panel-body">
            ${
              Object.keys(deptCounts).length === 0
                ? emptyBlock('No analytics data available yet', 'Add students to see department distribution.')
                : `<div class="hbar-list">${Object.entries(deptCounts)
                    .sort((a, b) => b[1] - a[1])
                    .map(
                      ([dept, count], i) => `
                  <div class="hbar-item">
                    <div class="hbar-label">${esc(dept)}</div>
                    <div class="hbar-track"><div class="hbar-fill" style="width:${(count / maxDept) * 100}%;background:${chartColors[i % chartColors.length]}"></div></div>
                    <div class="hbar-value">${count}</div>
                  </div>`
                    )
                    .join('')}</div>`
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><div><div class="panel-title">Average GPA by Department</div><div class="panel-subtitle">Out of 4.00 scale</div></div></div>
          <div class="panel-body">
            ${
              Object.keys(deptGpa).length === 0
                ? emptyBlock('No GPA data yet', 'GPA by department appears when students have grades.')
                : `<div class="hbar-list">${Object.entries(deptGpa)
                    .sort((a, b) => b[1] - a[1])
                    .map(
                      ([dept, gpa], i) => `
                  <div class="hbar-item">
                    <div class="hbar-label">${esc(dept)}</div>
                    <div class="hbar-track"><div class="hbar-fill" style="width:${(gpa / 4) * 100}%;background:${chartColors[i % chartColors.length]}"></div></div>
                    <div class="hbar-value">${gpa.toFixed(2)}</div>
                  </div>`
                    )
                    .join('')}</div>`
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><div><div class="panel-title">Enrollment by Semester</div><div class="panel-subtitle">Active enrollments per term</div></div></div>
          <div class="panel-body">
            ${
              Object.keys(semCounts).length === 0
                ? emptyBlock('No enrollments yet', 'Semester charts appear when enrollments exist.')
                : `<div class="chart-bars" style="height:160px">${Object.entries(semCounts)
                    .map(
                      ([sem, count]) => `
                  <div class="chart-bar-group">
                    <div class="chart-bar-value">${count}</div>
                    <div class="chart-bar" style="height:${(count / maxSem) * 100}%;background:var(--chart-2)"></div>
                    <div class="chart-bar-label">${esc(sem)}</div>
                  </div>`
                    )
                    .join('')}</div>`
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><div><div class="panel-title">Most Popular Courses</div><div class="panel-subtitle">By current enrollment</div></div></div>
          <div class="panel-body">
            ${
              popular.length === 0
                ? emptyBlock('No courses yet', 'Popularity rankings appear when courses are added.')
                : `<div class="hbar-list">${popular
                    .map(
                      (c, i) => `
                  <div class="hbar-item">
                    <div class="hbar-label">${esc(c.name)}</div>
                    <div class="hbar-track"><div class="hbar-fill" style="width:${((c.current_enrollment || 0) / maxPop) * 100}%;background:${chartColors[i % chartColors.length]}"></div></div>
                    <div class="hbar-value">${c.current_enrollment || 0}</div>
                  </div>`
                    )
                    .join('')}</div>`
            }
          </div>
        </div>
      </div>

      <div class="panel" style="margin-top:var(--space-5)">
        <div class="panel-header"><div><div class="panel-title">Course Capacity Utilization</div><div class="panel-subtitle">Percentage of seats filled</div></div></div>
        <div class="panel-body">
          ${
            utilization.length === 0
              ? emptyBlock('No courses yet', 'Capacity utilization appears when courses exist.')
              : `<div class="hbar-list">${utilization
                  .map((u) => {
                    const color =
                      u.pct >= 95 ? 'var(--color-error)' : u.pct >= 80 ? 'var(--color-warning)' : 'var(--color-success)';
                    return `
                  <div class="hbar-item" style="grid-template-columns:160px 1fr 80px">
                    <div class="hbar-label">${esc(u.name)}</div>
                    <div class="hbar-track"><div class="hbar-fill" style="width:${u.pct}%;background:${color}"></div></div>
                    <div class="hbar-value">${u.pct}% (${u.current}/${u.max})</div>
                  </div>`;
                  })
                  .join('')}</div>`
          }
        </div>
      </div>
    </div>
  `;
}
