"""Business logic for students."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..schema import DEPARTMENTS
from ..utils.exceptions import ConflictError, NotFoundError, ValidationError
from ..utils.identifiers import STUDENT_ID_RE, insert_with_generated_id, lookup_filter
from ..utils.serializers import serialize
from ..validators.student_validator import validate_student_create, validate_student_update
from .common import contains_regex, now, page_meta, page_params, parse_bool, parse_sort

DATE_FIELDS = ("date_of_birth", "enrollment_date")
SORTS = {"name": ["last_name", "first_name"], "gpa": ["gpa"], "year": ["academic_year"], "id": ["student_id"]}


def present(doc: Dict[str, Any]) -> Dict[str, Any]:
    out = serialize(doc, date_only=DATE_FIELDS)
    out.setdefault("gpa", None)
    return out


def find_student(db, ident: str) -> Dict[str, Any]:
    doc = db.students.find_one(lookup_filter(ident, STUDENT_ID_RE, "student_id", "student"))
    if doc is None:
        raise NotFoundError("Student not found.")
    return doc


def list_students(db, query: Dict[str, str]) -> Tuple[list, dict]:
    flt: Dict[str, Any] = {}
    dept = query.get("department")
    if dept:
        if dept not in DEPARTMENTS:
            raise ValidationError("Unknown department.")
        flt["department"] = dept
    year = query.get("academic_year") or query.get("year")
    if year:
        if not year.isdigit() or not 1 <= int(year) <= 5:
            raise ValidationError("academic_year must be between 1 and 5.")
        flt["academic_year"] = int(year)
    active = parse_bool(query, "is_active")
    if active is not None:
        flt["is_active"] = active
    rx = contains_regex(query.get("search", ""))
    if rx:
        flt["$or"] = [{f: rx} for f in ("first_name", "last_name", "email", "student_id")]
    page, limit = page_params(query)
    sort = parse_sort(query, SORTS, "name-asc")
    total = db.students.count_documents(flt)
    cursor = db.students.find(flt).sort(sort).skip((page - 1) * limit).limit(limit)
    return [present(d) for d in cursor], page_meta(total, page, limit)


def get_student(db, ident: str) -> Dict[str, Any]:
    return present(find_student(db, ident))


def _duplicate_message(exc: DuplicateKeyError) -> ConflictError:
    pattern = (exc.details or {}).get("keyPattern") or {}
    if "email" in pattern:
        return ConflictError("A student with this email already exists.", code="DUPLICATE_EMAIL")
    return ConflictError("A student with this student_id already exists.", code="DUPLICATE_STUDENT_ID")


def create_student(db, payload: Any) -> Dict[str, Any]:
    data = validate_student_create(payload)
    stamp = now()
    doc = dict(data)
    doc.setdefault("enrollment_date", stamp.replace(hour=0, minute=0, second=0, microsecond=0))
    doc["created_at"] = doc["updated_at"] = stamp
    try:
        if "student_id" in doc:
            db.students.insert_one(doc)
        else:
            insert_with_generated_id(db.students, doc, "student_id", "STU", 4)
    except DuplicateKeyError as exc:
        raise _duplicate_message(exc) from None
    return present(doc)


def update_student(db, ident: str, payload: Any) -> Dict[str, Any]:
    current = find_student(db, ident)
    sets, unset = validate_student_update(payload)
    sets["updated_at"] = now()
    update: Dict[str, Any] = {"$set": sets}
    if unset:
        update["$unset"] = {f: "" for f in unset}
    try:
        doc = db.students.find_one_and_update(
            {"_id": current["_id"]}, update, return_document=ReturnDocument.AFTER
        )
    except DuplicateKeyError as exc:
        raise _duplicate_message(exc) from None
    if doc is None:
        raise NotFoundError("Student not found.")
    return present(doc)


def delete_student(db, ident: str) -> None:
    """Restrict-then-deactivate policy (design D5): refuse when enrollment history exists."""
    current = find_student(db, ident)
    if db.enrollments.count_documents({"student_ref": current["_id"]}, limit=1):
        raise ConflictError(
            "This student has enrollment history and cannot be deleted. "
            "Deactivate the student instead (is_active = false).",
            code="DELETE_RESTRICTED",
            details={"can_deactivate": True, "student_id": current["student_id"]},
        )
    db.students.delete_one({"_id": current["_id"]})
