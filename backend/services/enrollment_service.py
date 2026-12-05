"""Business logic for enrollments (duplicate prevention, capacity checks, status transitions)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..utils.exceptions import (ConflictError, NotFoundError, UnprocessableError, ValidationError)
from ..utils.identifiers import ENROLLMENT_ID_RE, insert_with_generated_id, lookup_filter, parse_object_id
from ..utils.serializers import serialize
from ..utils.terms import term_label
from ..schema import STATUSES
from ..validators.enrollment_validator import validate_enrollment_create, validate_enrollment_update
from .common import contains_regex, now, page_meta, page_params, parse_sort
from .course_service import release_seat, reserve_seat, term_filter

#: Allowed status transitions (design 7.3). Same-status updates only change the grade.
TRANSITIONS = {
    "enrolled": {"dropped", "completed", "failed"},
    "dropped": {"enrolled"},
    "completed": {"failed"},
    "failed": {"completed"},
}

SORTS = {"date": ["enrollment_date"], "student": ["student_name"], "course": ["course_name"]}


def present(row: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten an aggregated enrollment (with ``student``/``course`` sub-documents)."""
    student, course = row.pop("student", None) or {}, row.pop("course", None) or {}
    out = serialize(row)
    out["student_id"] = student.get("student_id")
    out["student_name"] = f"{student.get('first_name', '')} {student.get('last_name', '')}".strip() or None
    out["course_id"] = course.get("course_id")
    out["course_name"] = course.get("course_name")
    out["term"] = out["semester"]
    out["semester"] = term_label(out["term"], out["academic_year"])
    out.setdefault("grade", None)
    return out


def _joined(match: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {"$match": match},
        {"$lookup": {"from": "students", "localField": "student_ref", "foreignField": "_id", "as": "student"}},
        {"$lookup": {"from": "courses", "localField": "course_ref", "foreignField": "_id", "as": "course"}},
        {"$addFields": {"student": {"$first": "$student"}, "course": {"$first": "$course"}}},
        {"$addFields": {"student_name": {"$concat": [
            {"$ifNull": ["$student.first_name", ""]}, " ", {"$ifNull": ["$student.last_name", ""]}]},
            "course_name": {"$ifNull": ["$course.course_name", ""]}}},
    ]


_PROJECT = {"$project": {"student_name": 0, "course_name": 0,
                         "student.email": 0, "student.date_of_birth": 0,
                         "course.description": 0}}


def _one(db, match: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    rows = list(db.enrollments.aggregate(_joined(match) + [{"$limit": 1}, _PROJECT]))
    return present(rows[0]) if rows else None


def get_enrollment(db, ident: str) -> Dict[str, Any]:
    flt = lookup_filter(ident, ENROLLMENT_ID_RE, "enrollment_id", "enrollment")
    out = _one(db, flt)
    if out is None:
        raise NotFoundError("Enrollment not found.")
    return out


def _find_raw(db, ident: str) -> Dict[str, Any]:
    doc = db.enrollments.find_one(lookup_filter(ident, ENROLLMENT_ID_RE, "enrollment_id", "enrollment"))
    if doc is None:
        raise NotFoundError("Enrollment not found.")
    return doc


def list_enrollments(db, query: Dict[str, str]) -> Tuple[list, dict]:
    match: Dict[str, Any] = {}
    if query.get("status"):
        if query["status"] not in STATUSES:
            raise ValidationError("Unknown status.")
        match["status"] = query["status"]
    if query.get("semester"):
        match.update(term_filter(query["semester"]))
    if query.get("academic_year"):
        match["academic_year"] = query["academic_year"]
    if query.get("student_id"):
        s = db.students.find_one(lookup_filter(query["student_id"], __import__("re").compile(r"^STU-\d{4}-\d{4}$"), "student_id", "student"), {"_id": 1})
        match["student_ref"] = s["_id"] if s else ObjectId("0" * 24)
    if query.get("course_id"):
        c = db.courses.find_one({"course_id": query["course_id"].upper()}, {"_id": 1})
        match["course_ref"] = c["_id"] if c else ObjectId("0" * 24)
    page, limit = page_params(query)
    sort = parse_sort(query, SORTS, "date-desc")
    pipeline = _joined(match)
    rx = contains_regex(query.get("search", ""))
    if rx:
        pipeline.append({"$match": {"$or": [{"student_name": rx}, {"course_name": rx},
                                            {"student.student_id": rx}, {"course.course_id": rx}]}})
    pipeline += [
        {"$sort": dict(sort)},
        _PROJECT,
        {"$facet": {"rows": [{"$skip": (page - 1) * limit}, {"$limit": limit}], "total": [{"$count": "n"}]}},
    ]
    res = next(db.enrollments.aggregate(pipeline))
    total = res["total"][0]["n"] if res["total"] else 0
    return [present(r) for r in res["rows"]], page_meta(total, page, limit)


# ---- helpers ------------------------------------------------------------------------------

def _resolve(db, collection, business_id, ref, business_field, pattern, label) -> Dict[str, Any]:
    if ref:
        doc = collection.find_one({"_id": parse_object_id(ref, f"{label}_ref")})
    else:
        doc = collection.find_one({business_field: business_id})
    if doc is None:
        raise UnprocessableError(f"Referenced {label} does not exist.", code=f"{label.upper()}_NOT_FOUND",
                                 details={"field": business_field})
    return doc


def _check_open(student: Dict[str, Any], course: Dict[str, Any]) -> None:
    if not student.get("is_active", False):
        raise UnprocessableError("The student is inactive and cannot be enrolled.", code="STUDENT_INACTIVE")
    if not course.get("is_active", False):
        raise ConflictError("The course is inactive (registration closed).", code="COURSE_CLOSED")


def _term_key(course_doc: Dict[str, Any], student_ref, course_ref) -> Dict[str, Any]:
    return {"student_ref": student_ref, "course_ref": course_ref, "semester": course_doc["semester"],
            "academic_year": course_doc["academic_year"], "status": "enrolled"}


def _duplicate() -> ConflictError:
    return ConflictError("The student already has an active enrollment in this course for this term.",
                         code="DUPLICATE_ENROLLMENT")


def _reserve_or_raise(db, course_id) -> None:
    if reserve_seat(db, course_id):
        return
    fresh = db.courses.find_one({"_id": course_id}, {"is_active": 1})
    if fresh is None:
        raise UnprocessableError("Referenced course does not exist.", code="COURSE_NOT_FOUND")
    if not fresh.get("is_active"):
        raise ConflictError("The course is inactive (registration closed).", code="COURSE_CLOSED")
    raise ConflictError("The course is full.", code="COURSE_FULL")


# ---- operations ---------------------------------------------------------------------------

def create_enrollment(db, payload: Any) -> Dict[str, Any]:
    data = validate_enrollment_create(payload)
    from ..utils.identifiers import COURSE_ID_RE, STUDENT_ID_RE
    student = _resolve(db, db.students, data["student_id"], data["student_ref"], "student_id", STUDENT_ID_RE, "student")
    course = _resolve(db, db.courses, data["course_id"], data["course_ref"], "course_id", COURSE_ID_RE, "course")
    _check_open(student, course)

    stamp = now()
    when = data["enrollment_date"]
    if when is None or when.date() == stamp.date():
        when = stamp
    doc: Dict[str, Any] = {
        "student_ref": student["_id"], "course_ref": course["_id"], "enrollment_date": when,
        "semester": course["semester"], "academic_year": course["academic_year"],  # copied, never from client
        "status": data["status"], "grade": data["grade"], "created_at": stamp, "updated_at": stamp,
    }
    seat_reserved = False
    try:
        if data["status"] == "enrolled":
            if db.enrollments.find_one(_term_key(course, student["_id"], course["_id"]), {"_id": 1}):
                raise _duplicate()
            _reserve_or_raise(db, course["_id"])
            seat_reserved = True
        if "enrollment_id" in data:
            doc["enrollment_id"] = data["enrollment_id"]
            db.enrollments.insert_one(doc)
        else:
            insert_with_generated_id(db.enrollments, doc, "enrollment_id", "ENR", 6)
    except DuplicateKeyError as exc:
        if seat_reserved:
            release_seat(db, course["_id"])
        pattern = (exc.details or {}).get("keyPattern") or {}
        if "enrollment_id" in pattern:
            raise ConflictError("An enrollment with this enrollment_id already exists.",
                                code="DUPLICATE_ENROLLMENT_ID") from None
        raise _duplicate() from None
    except BaseException:
        if seat_reserved:
            release_seat(db, course["_id"])
        raise
    return get_enrollment(db, str(doc["_id"]))


def update_enrollment(db, ident: str, payload: Any) -> Dict[str, Any]:
    changes = validate_enrollment_update(payload)
    current = _find_raw(db, ident)

    # Identity is immutable: tolerate the frontend echoing the same values, refuse different ones.
    if changes["student_id"]:
        s = db.students.find_one({"_id": current["student_ref"]}, {"student_id": 1})
        if not s or s["student_id"] != changes["student_id"]:
            raise UnprocessableError("The student of an enrollment cannot be changed.", code="IMMUTABLE_FIELD")
    if changes["course_id"]:
        c = db.courses.find_one({"_id": current["course_ref"]}, {"course_id": 1})
        norm = __import__("re").sub(r"[\s\-_]", "", changes["course_id"]).upper()
        if not c or c["course_id"] != norm:
            raise UnprocessableError("The course of an enrollment cannot be changed.", code="IMMUTABLE_FIELD")

    old = current["status"]
    new = changes.get("status", old)
    if "grade" in changes:
        grade = changes["grade"]
    else:
        grade = current.get("grade")
    if new in ("enrolled", "dropped"):
        if grade not in (None,):
            if "grade" in changes:
                raise ValidationError("Validation failed.",
                                      details={"fields": {"grade": "grade can only be set when the status is completed or failed."}})
            grade = None  # moving to enrolled/dropped clears an old grade
    if new != old and new not in TRANSITIONS.get(old, set()):
        raise ConflictError(f"Status transition {old} -> {new} is not allowed.", code="INVALID_TRANSITION",
                            details={"from": old, "to": new, "allowed": sorted(TRANSITIONS.get(old, set()))})

    sets = {"status": new, "grade": grade, "updated_at": now()}
    guard = {"_id": current["_id"], "status": old}
    course_ref = current["course_ref"]

    if new == old:
        updated = db.enrollments.find_one_and_update(guard, {"$set": sets}, return_document=ReturnDocument.AFTER)
        if updated is None:
            raise ConflictError("The enrollment was modified concurrently; reload and retry.", code="STATE_CHANGED")
    elif old == "enrolled":
        # Leaving 'enrolled': update the enrollment first, then free the seat (never overbooks).
        updated = db.enrollments.find_one_and_update(guard, {"$set": sets}, return_document=ReturnDocument.AFTER)
        if updated is None:
            raise ConflictError("The enrollment was modified concurrently; reload and retry.", code="STATE_CHANGED")
        release_seat(db, course_ref)
    elif new == "enrolled":
        # Returning to 'enrolled': same path as a new enrollment (checks, seat, then update).
        student = db.students.find_one({"_id": current["student_ref"]})
        course = db.courses.find_one({"_id": course_ref})
        if student is None or course is None:
            raise UnprocessableError("The student or course of this enrollment no longer exists.",
                                     code="BROKEN_REFERENCE")
        _check_open(student, course)
        if db.enrollments.find_one(_term_key(course, student["_id"], course["_id"]), {"_id": 1}):
            raise _duplicate()
        _reserve_or_raise(db, course_ref)
        try:
            updated = db.enrollments.find_one_and_update(guard, {"$set": sets}, return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            release_seat(db, course_ref)
            raise _duplicate() from None
        except BaseException:
            release_seat(db, course_ref)
            raise
        if updated is None:
            release_seat(db, course_ref)
            raise ConflictError("The enrollment was modified concurrently; reload and retry.", code="STATE_CHANGED")
    else:  # completed <-> failed
        updated = db.enrollments.find_one_and_update(guard, {"$set": sets}, return_document=ReturnDocument.AFTER)
        if updated is None:
            raise ConflictError("The enrollment was modified concurrently; reload and retry.", code="STATE_CHANGED")
    return get_enrollment(db, str(current["_id"]))


def delete_enrollment(db, ident: str) -> None:
    """Administrative correction: delete; frees the seat when the enrollment held one."""
    current = _find_raw(db, ident)
    removed = db.enrollments.find_one_and_delete({"_id": current["_id"]})
    if removed is None:
        raise NotFoundError("Enrollment not found.")
    if removed["status"] == "enrolled":
        release_seat(db, removed["course_ref"])
