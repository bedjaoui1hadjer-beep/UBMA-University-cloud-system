"""Business logic for courses (capacity, seat counter, deletion policy)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Tuple

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..schema import DEPARTMENTS
from ..utils.exceptions import ConflictError, NotFoundError, UnprocessableError, ValidationError
from ..utils.identifiers import COURSE_ID_RE, lookup_filter
from ..utils.serializers import serialize
from ..utils.terms import SEMESTERS, parse_term_label, term_label
from ..validators.course_validator import validate_course_create, validate_course_update
from .common import contains_regex, now, page_meta, page_params, parse_bool, parse_sort

log = logging.getLogger(__name__)
SORTS = {"name": ["course_name"], "enrollment": ["enrolled_count"], "credits": ["credits"], "id": ["course_id"]}


def present(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Schema fields plus the aliases the frontend expects (name, max_capacity, ...)."""
    out = serialize(doc)
    out["name"] = out["course_name"]
    out["max_capacity"] = out["maximum_capacity"]
    out["current_enrollment"] = out["enrolled_count"]
    out["available_seats"] = out["maximum_capacity"] - out["enrolled_count"]
    out["term"] = out["semester"]                       # raw enum value
    out["semester"] = term_label(out["term"], out["academic_year"])  # display label, e.g. "Fall 2025"
    return out


def find_course(db, ident: str) -> Dict[str, Any]:
    doc = db.courses.find_one(lookup_filter(ident, COURSE_ID_RE, "course_id", "course"))
    if doc is None:
        raise NotFoundError("Course not found.")
    return doc


def term_filter(value: str) -> Dict[str, str]:
    parsed = parse_term_label(value)
    if parsed:
        return {"semester": parsed[0], "academic_year": parsed[1]}
    if value in SEMESTERS:
        return {"semester": value}
    raise ValidationError("semester must be Fall, Spring, Summer or a label such as 'Fall 2025'.")


def list_courses(db, query: Dict[str, str]) -> Tuple[list, dict]:
    flt: Dict[str, Any] = {}
    if query.get("department"):
        if query["department"] not in DEPARTMENTS:
            raise ValidationError("Unknown department.")
        flt["department"] = query["department"]
    if query.get("semester"):
        flt.update(term_filter(query["semester"]))
    if query.get("academic_year"):
        flt["academic_year"] = query["academic_year"]
    active = parse_bool(query, "is_active")
    if active is not None:
        flt["is_active"] = active
    if parse_bool(query, "available"):
        flt["is_active"] = True
        flt["$expr"] = {"$lt": ["$enrolled_count", "$maximum_capacity"]}
    rx = contains_regex(query.get("search", ""))
    if rx:
        flt["$or"] = [{f: rx} for f in ("course_name", "course_id", "instructor")]
    page, limit = page_params(query)
    sort = parse_sort(query, SORTS, "name-asc")
    total = db.courses.count_documents(flt)
    cursor = db.courses.find(flt).sort(sort).skip((page - 1) * limit).limit(limit)
    return [present(d) for d in cursor], page_meta(total, page, limit)


def get_course(db, ident: str) -> Dict[str, Any]:
    return present(find_course(db, ident))


def create_course(db, payload: Any) -> Dict[str, Any]:
    data = validate_course_create(payload)
    stamp = now()
    doc = dict(data)
    doc["enrolled_count"] = 0  # always server-controlled
    doc["created_at"] = doc["updated_at"] = stamp
    try:
        db.courses.insert_one(doc)
    except DuplicateKeyError:
        raise ConflictError("A course with this course_id already exists.", code="DUPLICATE_COURSE_ID") from None
    return present(doc)


def update_course(db, ident: str, payload: Any) -> Dict[str, Any]:
    current = find_course(db, ident)
    sets, unset = validate_course_update(payload, current)
    term_changed = any(k in sets and sets[k] != current[k] for k in ("semester", "academic_year"))
    if term_changed and db.enrollments.count_documents({"course_ref": current["_id"]}, limit=1):
        raise ConflictError(
            "The term cannot change once the course has enrollments (their term is copied from the course).",
            code="TERM_LOCKED",
        )
    sets["updated_at"] = now()
    flt: Dict[str, Any] = {"_id": current["_id"]}
    if "maximum_capacity" in sets:
        # Atomic: capacity may never drop below the seats already taken.
        flt["enrolled_count"] = {"$lte": sets["maximum_capacity"]}
    update: Dict[str, Any] = {"$set": sets}
    if unset:
        update["$unset"] = {f: "" for f in unset}
    try:
        doc = db.courses.find_one_and_update(flt, update, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        raise ConflictError("A course with this course_id already exists.", code="DUPLICATE_COURSE_ID") from None
    if doc is None:
        if db.courses.count_documents({"_id": current["_id"]}):
            raise UnprocessableError(
                "maximum_capacity cannot be lower than the number of enrolled students.",
                code="CAPACITY_BELOW_ENROLLMENT",
            )
        raise NotFoundError("Course not found.")
    return present(doc)


def delete_course(db, ident: str) -> Dict[str, Any]:
    """Restrict-then-deactivate (design D5, 7.6).

    The course is deactivated first, which stops new seat reservations; the enrollment check
    that follows is then stable. A course with history stays deactivated and the delete is refused.
    """
    current = find_course(db, ident)
    db.courses.update_one({"_id": current["_id"], "is_active": True},
                          {"$set": {"is_active": False, "updated_at": now()}})
    if db.enrollments.count_documents({"course_ref": current["_id"]}, limit=1):
        refreshed = db.courses.find_one({"_id": current["_id"]})
        raise ConflictError(
            "This course has enrollment history and cannot be deleted; it has been deactivated instead "
            "(registration is closed, records are kept).",
            code="DELETE_RESTRICTED",
            details={"deactivated": True, "course": present(refreshed)},
        )
    db.courses.delete_one({"_id": current["_id"]})
    return {}


# ---- seat counter -------------------------------------------------------------------------

def reserve_seat(db, course_id) -> bool:
    """Atomic conditional ``$inc`` (design 7.4). True when a seat was reserved."""
    res = db.courses.update_one(
        {"_id": course_id, "is_active": True, "$expr": {"$lt": ["$enrolled_count", "$maximum_capacity"]}},
        {"$inc": {"enrolled_count": 1}, "$set": {"updated_at": now()}},
    )
    return res.modified_count == 1


def release_seat(db, course_id) -> None:
    try:
        db.courses.update_one(
            {"_id": course_id, "enrolled_count": {"$gt": 0}},
            {"$inc": {"enrolled_count": -1}, "$set": {"updated_at": now()}},
        )
    except Exception:  # counter drifts high, never low; audit M1 will report it
        log.exception("Could not release a seat for course %s", course_id)


def repair_enrolled_counts(db) -> int:
    """Recompute ``enrolled_count`` from the enrollments (repairs drift found by audit M1)."""
    fixed = 0
    for course in db.courses.find({}, {"enrolled_count": 1, "maximum_capacity": 1}):
        actual = db.enrollments.count_documents({"course_ref": course["_id"], "status": "enrolled"})
        if actual != course["enrolled_count"] and actual <= course["maximum_capacity"]:
            db.courses.update_one({"_id": course["_id"]}, {"$set": {"enrolled_count": actual, "updated_at": now()}})
            fixed += 1
    return fixed
