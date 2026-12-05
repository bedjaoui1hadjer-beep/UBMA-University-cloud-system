"""Validation rules for enrollment payloads (docs/database_design.md, section 2.4).

``semester``, ``academic_year`` and the student/course names sent by the frontend are
ignored: the term is always copied from the course (design D10).
"""

from __future__ import annotations

from typing import Any, Dict

from ..schema import STATUSES
from ..utils.identifiers import COURSE_ID_RE, STUDENT_ID_RE
from .common import MISSING, finish, get_date, get_enum, get_number, get_str, require_object

GRADE_STATUSES = ("completed", "failed")


def _ref(payload, errors, business_field, ref_field, pattern, upper=False):
    value = get_str(payload, business_field, errors, upper=upper)
    ref = get_str(payload, ref_field, errors)
    if value in (MISSING, None) and ref in (MISSING, None):
        if business_field not in errors:
            errors[business_field] = f"{business_field} is required."
        return None, None
    if value not in (MISSING, None):
        v = value.replace(" ", "")
        if business_field == "course_id":
            import re
            v = re.sub(r"[\-_]", "", v).upper()
        if not pattern.match(v):
            errors[business_field] = f"{business_field} has an invalid format."
            return None, None
        value = v
    return (value if value not in (MISSING, None) else None), (ref if ref not in (MISSING, None) else None)


def _check_grade(status, grade, errors):
    if grade not in (MISSING, None) and status not in GRADE_STATUSES:
        errors["grade"] = "grade can only be set when the status is completed or failed."


def validate_enrollment_create(payload: Any) -> Dict[str, Any]:
    payload = require_object(payload)
    errors: Dict[str, str] = {}
    s_id, s_ref = _ref(payload, errors, "student_id", "student_ref", STUDENT_ID_RE, upper=True)
    c_id, c_ref = _ref(payload, errors, "course_id", "course_ref", COURSE_ID_RE)
    status = get_enum(payload, "status", errors, STATUSES)
    status = "enrolled" if status in (MISSING, None) else status
    grade = get_number(payload, "grade", errors, low=0, high=100)
    _check_grade(status, grade, errors)
    when = get_date(payload, "enrollment_date", errors, keep_time=True)
    finish(errors)
    out: Dict[str, Any] = {
        "student_id": s_id, "student_ref": s_ref, "course_id": c_id, "course_ref": c_ref,
        "status": status, "grade": None if grade in (MISSING, None) else grade,
        "enrollment_date": None if when in (MISSING, None) else when,
    }
    eid = get_str(payload, "enrollment_id", errors, upper=True)
    if eid not in (MISSING, None):
        import re
        if not re.match(r"^ENR-[0-9]{4}-[0-9]{6}$", eid):
            errors["enrollment_id"] = "enrollment_id has an invalid format."
        out["enrollment_id"] = eid
    finish(errors)
    return out


def validate_enrollment_update(payload: Any) -> Dict[str, Any]:
    """Only ``status`` and ``grade`` can change; identity fields are checked by the service."""
    payload = require_object(payload)
    errors: Dict[str, str] = {}
    status = get_enum(payload, "status", errors, STATUSES)
    grade = get_number(payload, "grade", errors, low=0, high=100)
    out: Dict[str, Any] = {}
    if status not in (MISSING, None):
        out["status"] = status
    if grade is not MISSING:
        out["grade"] = grade  # None clears the grade
    sid = get_str(payload, "student_id", errors, upper=True)
    cid = get_str(payload, "course_id", errors)
    out["student_id"] = None if sid is MISSING else sid
    out["course_id"] = None if cid is MISSING else cid
    finish(errors)
    if "status" not in out and "grade" not in out:
        finish({"body": "Nothing to update: supply status and/or grade."})
    return out
