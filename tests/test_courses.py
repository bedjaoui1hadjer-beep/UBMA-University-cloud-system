"""Course API: CRUD, aliases, capacity rules, deletion policy (integration)."""

from .conftest import course_payload


def test_create_returns_schema_fields_and_frontend_aliases(api):
    status, body, _ = api.post("/api/courses", course_payload(course_id="cs-401"))
    assert status == 201
    c = body["data"]
    assert c["course_id"] == "CS401" and c["course_name"] == c["name"] == "Advanced Databases"
    assert c["maximum_capacity"] == c["max_capacity"] == 40
    assert c["enrolled_count"] == c["current_enrollment"] == 0 and c["available_seats"] == 40
    assert c["semester"] == "Fall 2025" and c["term"] == "Fall" and c["academic_year"] == "2025-2026"
    assert c["is_active"] is True


def test_client_cannot_set_enrolled_count(api):
    c = api.post("/api/courses", course_payload(current_enrollment=30, enrolled_count=30))[1]["data"]
    assert c["enrolled_count"] == 0


def test_duplicate_course_id_409(api, make_course):
    c = make_course()
    status, body, _ = api.post("/api/courses", course_payload(course_id=c["course_id"]))
    assert status == 409 and body["error"] == "DUPLICATE_COURSE_ID"


def test_validation_400(api):
    status, body, _ = api.post("/api/courses", course_payload(credits=99, semester="Winter 2025"))
    assert status == 400 and {"credits", "semester"} <= set(body["details"]["fields"])


def test_get_update_and_aliases_on_update(api, make_course):
    c = make_course()
    status, body, _ = api.put(f"/api/courses/{c['course_id']}", course_payload(
        course_id=c["course_id"], name="Databases II", max_capacity=25, current_enrollment=999))
    assert status == 200
    d = body["data"]
    assert d["name"] == "Databases II" and d["max_capacity"] == 25 and d["current_enrollment"] == 0
    assert api.get(f"/api/courses/{c['course_id'].lower()}")[0] == 200
    assert api.get("/api/courses/ZZ999")[0] == 404
    assert api.get("/api/courses/%%%")[0] == 400


def test_capacity_cannot_drop_below_enrollment(api, make_student, make_course):
    c = make_course(max_capacity=3)
    for _ in range(2):
        s = make_student()
        assert api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": c["course_id"]})[0] == 201
    status, body, _ = api.put(f"/api/courses/{c['course_id']}", {"max_capacity": 1})
    assert status == 422 and body["error"] == "CAPACITY_BELOW_ENROLLMENT"
    assert api.put(f"/api/courses/{c['course_id']}", {"max_capacity": 2})[0] == 200


def test_term_locked_once_enrollments_exist(api, make_student, make_course):
    c, s = make_course(), make_student()
    api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": c["course_id"]})
    status, body, _ = api.put(f"/api/courses/{c['course_id']}", {"semester": "Spring 2026"})
    assert status == 409 and body["error"] == "TERM_LOCKED"
    # echoing the same term (as the frontend edit form does) is fine
    assert api.put(f"/api/courses/{c['course_id']}", {"semester": "Fall 2025", "credits": 5})[0] == 200


def test_list_filters_and_sort(api, make_course):
    make_course(course_id="CS101", name="Intro", semester="Fall 2025", credits=3)
    make_course(course_id="MA101", name="Calculus", department="Mathematics", semester="Spring 2026", credits=6)
    assert len(api.get("/api/courses")[1]["data"]) == 2
    assert [c["course_id"] for c in api.get("/api/courses?department=Mathematics")[1]["data"]] == ["MA101"]
    assert [c["course_id"] for c in api.get("/api/courses?semester=Spring%202026")[1]["data"]] == ["MA101"]
    assert [c["course_id"] for c in api.get("/api/courses?sort=credits-desc")[1]["data"]] == ["MA101", "CS101"]
    assert api.get("/api/courses?search=calc")[1]["data"][0]["course_id"] == "MA101"
    assert api.get("/api/courses?semester=Winter")[0] == 400


def test_available_filter_excludes_full_and_inactive(api, make_student, make_course):
    full = make_course(course_id="CS201", max_capacity=1)
    make_course(course_id="CS202", max_capacity=5)
    closed = make_course(course_id="CS203", max_capacity=5)
    api.put(f"/api/courses/{closed['course_id']}", {"is_active": False})
    s = make_student()
    api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": full["course_id"]})
    assert [c["course_id"] for c in api.get("/api/courses?available=true")[1]["data"]] == ["CS202"]


def test_delete_without_history_then_404(api, make_course):
    c = make_course()
    assert api.delete(f"/api/courses/{c['course_id']}")[0] == 204
    assert api.get(f"/api/courses/{c['course_id']}")[0] == 404


def test_delete_with_history_is_refused_and_course_deactivated(api, make_student, make_course):
    c, s = make_course(), make_student()
    api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": c["course_id"]})
    status, body, _ = api.delete(f"/api/courses/{c['course_id']}")
    assert status == 409 and body["error"] == "DELETE_RESTRICTED"
    assert body["details"]["deactivated"] is True and body["details"]["course"]["is_active"] is False
    assert api.get(f"/api/courses/{c['course_id']}")[1]["data"]["is_active"] is False
    # registration is now closed
    s2 = make_student()
    status, body, _ = api.post("/api/enrollments", {"student_id": s2["student_id"], "course_id": c["course_id"]})
    assert status == 409 and body["error"] == "COURSE_CLOSED"
