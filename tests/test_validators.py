"""Payload validators (no database needed)."""

import pytest

from backend.utils.exceptions import ValidationError
from backend.utils.terms import parse_term_label, term_label
from backend.validators.course_validator import normalise_course_id, validate_course_create, validate_course_update
from backend.validators.enrollment_validator import validate_enrollment_create, validate_enrollment_update
from backend.validators.student_validator import validate_student_create, validate_student_update

from .conftest import course_payload, student_payload


def fields(exc):
    return exc.value.details["fields"]


def test_valid_student_normalised():
    out = validate_student_create(student_payload(email="  AMINA@Univ-Annaba.DZ ", gpa=None))
    assert out["email"] == "amina@univ-annaba.dz" and "gpa" not in out and out["is_active"] is True
    assert out["academic_year"] == 4 and out["date_of_birth"].hour == 0


@pytest.mark.parametrize("over,field", [
    ({"first_name": ""}, "first_name"), ({"last_name": "x" * 51}, "last_name"),
    ({"email": "nope"}, "email"), ({"department": "Law"}, "department"),
    ({"academic_year": 6}, "academic_year"), ({"academic_year": True}, "academic_year"),
    ({"gpa": 4.5}, "gpa"), ({"gpa": -1}, "gpa"), ({"gpa": "abc"}, "gpa"),
    ({"date_of_birth": "2040-01-01"}, "date_of_birth"), ({"date_of_birth": "17/04/2002"}, "date_of_birth"),
    ({"student_id": "STU001"}, "student_id"), ({"gender": "x"}, "gender"),
])
def test_invalid_student_fields(over, field):
    with pytest.raises(ValidationError) as exc:
        validate_student_create(student_payload(**over))
    assert field in fields(exc)


def test_student_required_fields_reported_together():
    with pytest.raises(ValidationError) as exc:
        validate_student_create({})
    assert {"first_name", "last_name", "email", "date_of_birth", "department", "academic_year"} <= set(fields(exc))


def test_student_body_must_be_object():
    with pytest.raises(ValidationError):
        validate_student_create(["x"])


def test_student_update_null_gpa_unsets_and_empty_rejected():
    sets, unset = validate_student_update({"gpa": None})
    assert unset == ["gpa"] and sets == {}
    with pytest.raises(ValidationError):
        validate_student_update({"unknown": 1})


def test_course_accepts_frontend_names_and_label():
    out = validate_course_create(course_payload(course_id="cs-401", semester="Spring 2026", max_capacity=30))
    assert out["course_id"] == "CS401" and out["course_name"] == "Advanced Databases"
    assert out["maximum_capacity"] == 30 and (out["semester"], out["academic_year"]) == ("Spring", "2025-2026")


def test_course_accepts_schema_names_with_explicit_year():
    p = {"course_id": "MATH101", "course_name": "Calculus", "department": "Mathematics", "instructor": "X",
         "credits": 5, "maximum_capacity": 10, "semester": "Fall", "academic_year": "2025-2026"}
    assert validate_course_create(p)["academic_year"] == "2025-2026"


@pytest.mark.parametrize("over,field", [
    ({"course_id": "C1"}, "course_id"), ({"credits": 0}, "credits"), ({"credits": 13}, "credits"),
    ({"max_capacity": 0}, "maximum_capacity"), ({"max_capacity": 1001}, "maximum_capacity"),
    ({"semester": "Winter 2025"}, "semester"), ({"semester": "Fall"}, "academic_year"),
    ({"department": "Law"}, "department"), ({"name": ""}, "name"),
])
def test_invalid_course_fields(over, field):
    with pytest.raises(ValidationError) as exc:
        validate_course_create(course_payload(**over))
    assert field in fields(exc)


def test_course_academic_year_must_be_consecutive():
    with pytest.raises(ValidationError):
        validate_course_create(course_payload(semester="Fall", academic_year="2025-2030"))


def test_course_update_keeps_existing_term_when_label_matches():
    existing = {"semester": "Fall", "academic_year": "2025-2026"}
    sets, _ = validate_course_update({"semester": "Fall 2025", "credits": 4}, existing)
    assert sets["academic_year"] == "2025-2026" and sets["credits"] == 4


def test_term_label_roundtrip():
    for label in ("Fall 2025", "Spring 2026", "Summer 2026"):
        sem, year = parse_term_label(label)
        assert term_label(sem, year) == label
    assert normalise_course_id(" cs 401 ") == "CS401"


def test_enrollment_create_defaults_and_rules():
    out = validate_enrollment_create({"student_id": "stu-2025-0001", "course_id": "cs-401"})
    assert out["status"] == "enrolled" and out["student_id"] == "STU-2025-0001" and out["course_id"] == "CS401"
    with pytest.raises(ValidationError):
        validate_enrollment_create({"course_id": "CS401"})
    with pytest.raises(ValidationError) as exc:
        validate_enrollment_create({"student_id": "STU-2025-0001", "course_id": "CS401", "grade": 12})
    assert "grade" in fields(exc)
    with pytest.raises(ValidationError):
        validate_enrollment_create({"student_id": "STU-2025-0001", "course_id": "CS401", "status": "pending"})


def test_enrollment_update_requires_something():
    with pytest.raises(ValidationError):
        validate_enrollment_update({"semester": "Fall 2025"})
    assert validate_enrollment_update({"grade": None})["grade"] is None
