"""Enrollment API: rules, seat counter, concurrency, transitions, integrity (integration)."""

import threading

from pymongo.errors import DuplicateKeyError, WriteError
import pytest

from .conftest import student_payload


def enroll(api, s, c, **extra):
    return api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": c["course_id"], **extra})


def seats(api, c):
    return api.get(f"/api/courses/{c['course_id']}")[1]["data"]["enrolled_count"]


def test_create_populates_references_and_copies_term_from_course(api, db, make_student, make_course):
    s, c = make_student(), make_course(semester="Spring 2026")
    status, body, _ = enroll(api, s, c, semester="Fall 1999", academic_year=3, student_name="x", course_name="y")
    assert status == 201
    e = body["data"]
    assert e["enrollment_id"].startswith("ENR-") and len(e["enrollment_id"]) == 15
    assert (e["student_id"], e["course_id"]) == (s["student_id"], c["course_id"])
    assert e["student_name"] == "Amina Benali" and e["course_name"] == "Advanced Databases"
    assert e["semester"] == "Spring 2026" and e["academic_year"] == "2025-2026"   # client values ignored
    assert e["status"] == "enrolled" and e["grade"] is None
    raw = db.enrollments.find_one({"enrollment_id": e["enrollment_id"]})
    assert str(raw["student_ref"]) == s["id"] and str(raw["course_ref"]) == c["id"]
    assert seats(api, c) == 1


def test_unknown_references_are_422(api, make_student, make_course):
    s, c = make_student(), make_course()
    assert api.post("/api/enrollments", {"student_id": "STU-2000-9999", "course_id": c["course_id"]})[0] == 422
    assert api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": "ZZ999"})[0] == 422
    status, body, _ = api.post("/api/enrollments", {"student_ref": "0" * 24, "course_ref": c["id"]})
    assert status == 422 and body["error"] == "STUDENT_NOT_FOUND"
    assert api.post("/api/enrollments", {"student_ref": "xyz", "course_ref": c["id"]})[0] == 400
    assert seats(api, c) == 0


def test_inactive_student_and_inactive_course_rejected(api, make_student, make_course):
    s, c = make_student(is_active=False), make_course()
    status, body, _ = enroll(api, s, c)
    assert status == 422 and body["error"] == "STUDENT_INACTIVE"
    s2, c2 = make_student(), make_course()
    api.put(f"/api/courses/{c2['course_id']}", {"is_active": False})
    assert enroll(api, s2, c2)[0] == 409 and seats(api, c2) == 0


def test_duplicate_active_enrollment_409_and_seat_not_leaked(api, make_student, make_course):
    s, c = make_student(), make_course()
    assert enroll(api, s, c)[0] == 201
    status, body, _ = enroll(api, s, c)
    assert status == 409 and body["error"] == "DUPLICATE_ENROLLMENT"
    assert seats(api, c) == 1


def test_partial_unique_index_enforces_duplicates_even_without_application_check(db, make_student, make_course):
    from datetime import datetime, timezone
    from bson import ObjectId
    now = datetime.now(timezone.utc)
    doc = lambda n, st: {"enrollment_id": f"ENR-2025-{n:06d}", "student_ref": ObjectId("1" * 24),
                         "course_ref": ObjectId("2" * 24), "enrollment_date": now, "semester": "Fall",
                         "academic_year": "2025-2026", "status": st, "created_at": now, "updated_at": now}
    db.enrollments.insert_one(doc(1, "enrolled"))
    with pytest.raises(DuplicateKeyError):
        db.enrollments.insert_one(doc(2, "enrolled"))
    db.enrollments.insert_one(doc(3, "dropped"))      # history is outside the partial index
    db.enrollments.insert_one(doc(4, "dropped"))


def test_course_full_returns_409(api, make_student, make_course):
    c = make_course(max_capacity=2)
    for _ in range(2):
        assert enroll(api, make_student(), c)[0] == 201
    status, body, _ = enroll(api, make_student(), c)
    assert status == 409 and body["error"] == "COURSE_FULL" and seats(api, c) == 2


def test_concurrent_requests_never_exceed_capacity(api, db, make_student, make_course):
    capacity, attempts = 5, 24
    c = make_course(max_capacity=capacity)
    students = [make_student() for _ in range(attempts)]
    results, barrier = [], threading.Barrier(attempts)

    def worker(s):
        barrier.wait()
        results.append(enroll(api, s, c)[0])

    threads = [threading.Thread(target=worker, args=(s,)) for s in students]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(201) == capacity
    assert results.count(409) == attempts - capacity
    assert seats(api, c) == capacity
    assert db.enrollments.count_documents({"course_ref": db.courses.find_one({})["_id"], "status": "enrolled"}) == capacity
    assert api.get("/api/analytics/audit/seat-counters")[1]["data"] == []


def test_concurrent_duplicate_requests_for_same_student_create_one(api, db, make_student, make_course):
    s, c = make_student(), make_course()
    results, barrier = [], threading.Barrier(10)

    def worker():
        barrier.wait()
        results.append(enroll(api, s, c)[0])

    threads = [threading.Thread(target=worker) for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(201) == 1 and results.count(409) == 9
    assert seats(api, c) == 1


def test_database_validator_blocks_overbooking_even_with_unconditional_inc(db, make_course, api):
    c = make_course(max_capacity=1)
    db.courses.update_one({"course_id": c["course_id"]}, {"$inc": {"enrolled_count": 1}})
    with pytest.raises(WriteError):
        db.courses.update_one({"course_id": c["course_id"]}, {"$inc": {"enrolled_count": 1}})


def test_status_transitions_and_seat_accounting(api, make_student, make_course):
    s, c = make_student(), make_course()
    e = enroll(api, s, c)[1]["data"]
    eid = e["enrollment_id"]
    assert seats(api, c) == 1
    status, body, _ = api.put(f"/api/enrollments/{eid}", {"status": "dropped"})
    assert status == 200 and body["data"]["status"] == "dropped" and seats(api, c) == 0
    # dropped -> enrolled again (history kept, new active record is the same row)
    status, body, _ = api.put(f"/api/enrollments/{eid}", {"status": "enrolled"})
    assert status == 200 and seats(api, c) == 1
    status, body, _ = api.put(f"/api/enrollments/{eid}", {"status": "completed", "grade": 15.5})
    assert status == 200 and body["data"]["grade"] == 15.5 and seats(api, c) == 0
    status, body, _ = api.put(f"/api/enrollments/{eid}", {"status": "enrolled"})
    assert status == 409 and body["error"] == "INVALID_TRANSITION"
    status, body, _ = api.put(f"/api/enrollments/{eid}", {"status": "failed"})
    assert status == 200 and body["data"]["status"] == "failed"
    assert seats(api, c) == 0


def test_redrop_then_reenroll_blocked_when_another_active_exists(api, db, make_student, make_course):
    s, c = make_student(), make_course()
    first = enroll(api, s, c)[1]["data"]
    api.put(f"/api/enrollments/{first['enrollment_id']}", {"status": "dropped"})
    second = enroll(api, s, c)
    assert second[0] == 201                       # new active enrollment after a drop is allowed
    status, body, _ = api.put(f"/api/enrollments/{first['enrollment_id']}", {"status": "enrolled"})
    assert status == 409 and body["error"] == "DUPLICATE_ENROLLMENT"
    assert seats(api, c) == 1


def test_reenroll_into_full_course_fails_without_changing_counter(api, make_student, make_course):
    c = make_course(max_capacity=1)
    a, b = make_student(), make_student()
    ea = enroll(api, a, c)[1]["data"]
    api.put(f"/api/enrollments/{ea['enrollment_id']}", {"status": "dropped"})
    assert enroll(api, b, c)[0] == 201
    status, body, _ = api.put(f"/api/enrollments/{ea['enrollment_id']}", {"status": "enrolled"})
    assert status == 409 and body["error"] == "COURSE_FULL" and seats(api, c) == 1


def test_identity_is_immutable_but_echo_is_tolerated(api, make_student, make_course):
    s, c, other = make_student(), make_course(), make_student()
    e = enroll(api, s, c)[1]["data"]
    ok_status, *_ = api.put(f"/api/enrollments/{e['enrollment_id']}",
                            {**e, "grade": None, "status": "enrolled"})
    assert ok_status == 200
    status, body, _ = api.put(f"/api/enrollments/{e['enrollment_id']}", {"student_id": other["student_id"], "grade": None})
    assert status == 422 and body["error"] == "IMMUTABLE_FIELD"


def test_grade_rules(api, make_student, make_course):
    s, c = make_student(), make_course()
    e = enroll(api, s, c)[1]["data"]
    assert api.put(f"/api/enrollments/{e['enrollment_id']}", {"grade": 12})[0] == 400      # not completed yet
    assert api.put(f"/api/enrollments/{e['enrollment_id']}", {"status": "completed", "grade": 101})[0] == 400
    assert api.put(f"/api/enrollments/{e['enrollment_id']}", {"status": "completed", "grade": 0})[0] == 200


def test_create_with_non_enrolled_status_takes_no_seat(api, make_student, make_course):
    s, c = make_student(), make_course()
    status, body, _ = enroll(api, s, c, status="completed", grade=14)
    assert status == 201 and body["data"]["grade"] == 14 and seats(api, c) == 0


def test_delete_enrollment_frees_seat_and_404(api, make_student, make_course):
    s, c = make_student(), make_course()
    e = enroll(api, s, c)[1]["data"]
    assert api.delete(f"/api/enrollments/{e['enrollment_id']}")[0] == 204
    assert seats(api, c) == 0 and api.get(f"/api/enrollments/{e['enrollment_id']}")[0] == 404
    assert api.delete(f"/api/enrollments/{e['enrollment_id']}")[0] == 404


def test_list_filters_search_sort(api, make_student, make_course):
    s1, s2 = make_student(first_name="Zed", last_name="Zulu"), make_student(first_name="Abe", last_name="Alpha")
    c1, c2 = make_course(name="Algebra", semester="Fall 2025"), make_course(name="Biology 1", semester="Spring 2026")
    e1 = enroll(api, s1, c1)[1]["data"]
    enroll(api, s2, c2)
    api.put(f"/api/enrollments/{e1['enrollment_id']}", {"status": "dropped"})
    body = api.get("/api/enrollments")[1]
    assert body["meta"]["total"] == 2
    assert len(api.get("/api/enrollments?status=dropped")[1]["data"]) == 1
    assert len(api.get("/api/enrollments?semester=Spring%202026")[1]["data"]) == 1
    assert api.get("/api/enrollments?search=alpha")[1]["data"][0]["student_name"] == "Abe Alpha"
    assert api.get("/api/enrollments?search=biology")[1]["meta"]["total"] == 1
    assert [e["student_name"] for e in api.get("/api/enrollments?sort=student-asc")[1]["data"]] == ["Abe Alpha", "Zed Zulu"]
    assert len(api.get(f"/api/enrollments?student_id={s1['student_id']}")[1]["data"]) == 1
    assert api.get("/api/enrollments?status=pending")[0] == 400


def test_referential_audit_reports_orphans(api, db, make_student, make_course):
    s, c = make_student(), make_course()
    enroll(api, s, c)
    db.students.delete_one({"student_id": s["student_id"]})      # bypasses the API on purpose
    rows = api.get("/api/analytics/audit/orphans")[1]["data"]
    assert len(rows) == 1 and rows[0]["student_missing"] is True and rows[0]["course_missing"] is False


def test_seat_counter_audit_detects_and_repair_fixes_drift(api, db, make_student, make_course):
    from backend.services.course_service import repair_enrolled_counts
    s, c = make_student(), make_course()
    enroll(api, s, c)
    db.courses.update_one({"course_id": c["course_id"]}, {"$set": {"enrolled_count": 0}})
    rows = api.get("/api/analytics/audit/seat-counters")[1]["data"]
    assert rows == [{"course_id": c["course_id"], "enrolled_count": 0, "actual_count": 1}]
    assert repair_enrolled_counts(db) == 1 and seats(api, c) == 1
