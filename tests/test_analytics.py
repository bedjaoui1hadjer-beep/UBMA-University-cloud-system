"""Analytics endpoints: aggregation pipelines Q1-Q10 on a known data set (integration)."""

import pytest

from .conftest import student_payload


@pytest.fixture()
def world(api, make_student, make_course):
    s = {
        "a": make_student(first_name="Ann", last_name="A", department="Computer Science", gpa=4.0),
        "b": make_student(first_name="Bob", last_name="B", department="Computer Science", gpa=3.0),
        "c": make_student(first_name="Cy", last_name="C", department="Mathematics", gpa=2.0),
        "d": make_student(first_name="Di", last_name="D", department="Mathematics", gpa=None),
        "x": make_student(first_name="Xi", last_name="X", department="Physics", gpa=3.8, is_active=False),
    }
    c = {
        "db": make_course(course_id="CS401", name="Databases", semester="Fall 2025", max_capacity=4),
        "os": make_course(course_id="CS402", name="OS", semester="Fall 2025", max_capacity=10),
        "an": make_course(course_id="MA201", name="Analysis", department="Mathematics", semester="Spring 2026", max_capacity=2),
    }
    def enr(a, b, **kw):
        st, body, _ = api.post("/api/enrollments", {"student_id": s[a]["student_id"], "course_id": c[b]["course_id"], **kw})
        assert st == 201, body
        return body["data"]
    enr("a", "db"); enr("b", "db"); enr("c", "db"); enr("a", "os")          # Ann in 2 Fall courses
    enr("c", "an"); enr("b", "an")                                        # Analysis is full
    dropped = enr("b", "os")
    api.put(f"/api/enrollments/{dropped['enrollment_id']}", {"status": "dropped"})
    return s, c


def data(api, path):
    status, body, _ = api.get(path)
    assert status == 200, body
    return body["data"]


def test_students_per_department_q3(api, world):
    rows = {r["department"]: r["student_count"] for r in data(api, "/api/analytics/students-per-department")}
    assert rows == {"Computer Science": 2, "Mathematics": 2, "Physics": 1}
    active = {r["department"]: r["student_count"] for r in data(api, "/api/analytics/students-per-department?active_only=true")}
    assert "Physics" not in active


def test_average_gpa_q4_ignores_students_without_gpa(api, world):
    rows = {r["department"]: r for r in data(api, "/api/analytics/gpa-by-department")}
    assert rows["Computer Science"]["average_gpa"] == 3.5 and rows["Computer Science"]["highest_gpa"] == 4.0
    assert rows["Mathematics"]["average_gpa"] == 2.0 and rows["Mathematics"]["students_with_gpa"] == 1


def test_course_popularity_q5_ranks_with_ties_and_fill_rate(api, world):
    rows = data(api, "/api/analytics/course-popularity")
    top = rows[0]
    assert (top["rank"], top["course_id"], top["enrollment_count"]) == (1, "CS401", 3)
    assert top["fill_rate_percent"] == 75.0
    by_id = {r["course_id"]: r for r in rows}
    assert by_id["MA201"]["enrollment_count"] == 2 and by_id["CS402"]["enrollment_count"] == 1   # dropped excluded
    assert by_id["MA201"]["rank"] == 2 and by_id["CS402"]["rank"] == 3
    assert [r["course_id"] for r in data(api, "/api/analytics/course-popularity?academic_year=2025-2026")][0] == "CS401"
    assert api.get("/api/analytics/course-popularity?limit=0")[0] == 400


def test_multi_course_students_q6(api, world):
    rows = data(api, "/api/analytics/multi-course-students?semester=Fall%202025")
    assert [(r["full_name"], r["course_count"], sorted(r["courses"])) for r in rows] == [("Ann A", 2, ["CS401", "CS402"])]
    assert rows[0]["label"] == "Fall 2025"
    assert data(api, "/api/analytics")["multi_course_students"] == 1


def test_enrollment_distribution_q7(api, world):
    rows = {r["label"]: r for r in data(api, "/api/analytics/enrollment-distribution")}
    assert rows["Fall 2025"]["total"] == 5 and rows["Fall 2025"]["by_status"] == {"enrolled": 4, "dropped": 1}
    assert rows["Spring 2026"]["by_status"] == {"enrolled": 2}
    assert round(sum(r["share_percent"] for r in rows.values())) == 100


def test_available_courses_q8_excludes_full(api, world):
    rows = data(api, "/api/analytics/available-courses")
    assert [r["course_id"] for r in rows] == ["CS402", "CS401"]      # most available first
    assert rows[0]["available_seats"] == 9
    assert [r["course_id"] for r in data(api, "/api/analytics/available-courses?semester=Spring%202026")] == []


def test_transcript_q9_and_students_without_enrollment_q10(api, world):
    s, _ = world
    rows = data(api, f"/api/analytics/transcript/{s['b']['student_id']}")
    assert [(r["course_id"], r["status"]) for r in rows] == [("CS401", "enrolled"), ("CS402", "dropped"), ("MA201", "enrolled")]
    assert data(api, f"/api/analytics/transcript/{s['d']['student_id']}") == []
    missing = data(api, "/api/analytics/students-without-enrollment")
    assert [m["student_id"] for m in missing] == [s["d"]["student_id"]]     # inactive Xi excluded


def test_simple_finders_q1_q2(api, world):
    assert [r["first_name"] for r in data(api, "/api/analytics/department-students?department=Computer%20Science")] == ["Ann", "Bob"]
    assert [r["first_name"] for r in data(api, "/api/analytics/high-gpa-students?min=3.5")] == ["Ann", "Xi"]
    assert api.get("/api/analytics/department-students?department=Law")[0] == 400
    assert api.get("/api/analytics/high-gpa-students?min=9")[0] == 400


def test_dashboard_bundle_matches_data(api, world):
    d = data(api, "/api/analytics")
    assert d["totals"] == {"students": 5, "active_students": 4, "courses": 3, "active_courses": 3,
                           "enrollments": 7, "active_enrollments": 6}
    assert d["average_gpa"] == 3.0                                  # active students with a GPA: 4,3,2
    util = {u["course_id"]: u["utilization_percent"] for u in d["capacity_utilization"]}
    assert util == {"CS401": 75, "CS402": 10, "MA201": 100}
    assert d["average_capacity_utilization"] == round((75 + 10 + 100) / 3)
    assert {t["label"]: t["count"] for t in d["active_enrollments_by_term"]} == {"Fall 2025": 4, "Spring 2026": 2}


def test_analytics_on_empty_database_is_well_formed(api):
    d = api.get("/api/analytics")[1]["data"]
    assert d["totals"]["students"] == 0 and d["average_gpa"] is None
    assert d["students_per_department"] == [] and d["average_capacity_utilization"] == 0
