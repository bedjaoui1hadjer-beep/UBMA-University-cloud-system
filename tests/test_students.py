"""Student API: CRUD, validation, duplicates, deletion policy (integration)."""

from .conftest import student_payload


def test_create_generates_business_id_and_serialises(api, db):
    status, body, _ = api.post("/api/students", student_payload(email="a@univ-annaba.dz"))
    assert status == 201
    s = body["data"]
    year = s["created_at"][:4]
    assert s["student_id"] == f"STU-{year}-0001"
    assert s["id"] and len(s["id"]) == 24            # ObjectId serialised
    assert s["date_of_birth"] == "2002-04-17" and s["enrollment_date"] == "2021-09-15"
    assert s["created_at"].endswith("Z") and s["is_active"] is True and s["gpa"] == 3.62
    stored = db.students.find_one({"student_id": s["student_id"]})
    assert isinstance(stored["academic_year"], int) and stored["date_of_birth"].hour == 0


def test_ids_are_sequential_and_unique(api, make_student):
    ids = [make_student()["student_id"] for _ in range(3)]
    assert [i[-4:] for i in ids] == ["0001", "0002", "0003"]


def test_get_by_business_key_and_by_objectid_and_404(api, make_student):
    s = make_student()
    for ident in (s["student_id"], s["id"]):
        status, body, _ = api.get(f"/api/students/{ident}")
        assert status == 200 and body["data"]["email"] == s["email"]
    assert api.get("/api/students/STU-2000-9999")[0] == 404
    assert api.get("/api/students/not-an-id")[0] == 400


def test_gpa_is_optional_and_returned_as_null(api, make_student):
    s = make_student(gpa=None)
    assert s["gpa"] is None


def test_validation_errors_are_400_with_field_details(api):
    status, body, _ = api.post("/api/students", {"first_name": "", "email": "bad"})
    assert status == 400 and body["error"] == "VALIDATION_ERROR"
    assert {"first_name", "email", "department"} <= set(body["details"]["fields"])
    assert "Traceback" not in str(body)


def test_duplicate_email_is_409(api, make_student):
    s = make_student()
    status, body, _ = api.post("/api/students", student_payload(email=s["email"].upper()))
    assert status == 409 and body["error"] == "DUPLICATE_EMAIL"


def test_duplicate_explicit_business_id_is_409(api, make_student):
    make_student(student_id="STU-2025-0007")
    status, body, _ = api.post("/api/students", student_payload(student_id="STU-2025-0007"))
    assert status == 409 and body["error"] == "DUPLICATE_STUDENT_ID"


def test_update_full_payload_like_frontend_and_partial(api, make_student):
    s = make_student()
    status, body, _ = api.put(f"/api/students/{s['student_id']}",
                              student_payload(email=s["email"], first_name="Sara", gpa=None, is_active=True))
    assert status == 200 and body["data"]["first_name"] == "Sara" and body["data"]["gpa"] is None
    assert body["data"]["updated_at"] >= s["updated_at"]
    status, body, _ = api.put(f"/api/students/{s['student_id']}", {"academic_year": 5})
    assert status == 200 and body["data"]["academic_year"] == 5 and body["data"]["first_name"] == "Sara"
    assert api.call("PATCH", f"/api/students/{s['student_id']}", {"gpa": 3.9})[1]["data"]["gpa"] == 3.9


def test_update_to_existing_email_is_409_and_unknown_is_404(api, make_student):
    a, b = make_student(), make_student()
    assert api.put(f"/api/students/{b['student_id']}", {"email": a["email"]})[0] == 409
    assert api.put("/api/students/STU-2000-9999", {"gpa": 3})[0] == 404


def test_list_filters_search_sort_and_pagination(api, make_student):
    make_student(last_name="Zeta", first_name="A", department="Physics", academic_year=1, gpa=2.0)
    make_student(last_name="Alpha", first_name="B", department="Computer Science", academic_year=2, gpa=3.9)
    make_student(last_name="Mid", first_name="C", department="Computer Science", academic_year=2, gpa=3.0, is_active=False)
    status, body, _ = api.get("/api/students")
    assert status == 200 and body["meta"]["total"] == 3
    assert [s["last_name"] for s in body["data"]] == ["Alpha", "Mid", "Zeta"]
    assert [s["last_name"] for s in api.get("/api/students?sort=gpa-desc")[1]["data"]] == ["Alpha", "Mid", "Zeta"]
    assert len(api.get("/api/students?department=Computer%20Science")[1]["data"]) == 2
    assert len(api.get("/api/students?year=1")[1]["data"]) == 1
    assert len(api.get("/api/students?is_active=false")[1]["data"]) == 1
    assert api.get("/api/students?search=alp")[1]["data"][0]["last_name"] == "Alpha"
    page = api.get("/api/students?limit=2&page=2")[1]
    assert len(page["data"]) == 1 and page["meta"]["pages"] == 2
    assert api.get("/api/students?department=Law")[0] == 400
    assert api.get("/api/students?sort=bogus")[0] == 400
    assert api.get("/api/students?limit=0")[0] == 400


def test_search_is_not_a_regex_injection(api, make_student):
    make_student()
    status, body, _ = api.get("/api/students?search=.*")
    assert status == 200 and body["data"] == []


def test_delete_without_history_is_hard_delete(api, make_student):
    s = make_student()
    assert api.delete(f"/api/students/{s['student_id']}")[0] == 204
    assert api.get(f"/api/students/{s['student_id']}")[0] == 404


def test_delete_with_enrollments_is_restricted_then_deactivate(api, make_student, make_course):
    s, c = make_student(), make_course()
    assert api.post("/api/enrollments", {"student_id": s["student_id"], "course_id": c["course_id"]})[0] == 201
    status, body, _ = api.delete(f"/api/students/{s['student_id']}")
    assert status == 409 and body["error"] == "DELETE_RESTRICTED" and body["details"]["can_deactivate"] is True
    status, body, _ = api.put(f"/api/students/{s['student_id']}", {"is_active": False})
    assert status == 200 and body["data"]["is_active"] is False
    # history preserved
    assert api.get("/api/enrollments")[1]["meta"]["total"] == 1
