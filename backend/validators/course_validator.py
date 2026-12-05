"""Validation rules for course payloads (docs/database_design.md, section 2.3).

The frontend uses ``name``/``max_capacity`` and a free-text semester such as ``Fall 2025``;
the schema uses ``course_name``/``maximum_capacity`` plus ``semester`` + ``academic_year``.
Both spellings are accepted on input.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from ..schema import DEPARTMENTS
from ..utils.identifiers import COURSE_ID_RE
from ..utils.terms import SEMESTERS, is_valid_academic_year, parse_term_label
from .common import MISSING, finish, get_bool, get_enum, get_int, get_str, require_object


def normalise_course_id(value: str) -> str:
    """``cs-401`` / ``CS 401`` -> ``CS401``."""
    return re.sub(r"[\s\-_]", "", value or "").upper()


def _term(payload: Dict[str, Any], errors: Dict[str, str], existing: Optional[Dict[str, Any]]):
    """Resolve (semester, academic_year) from the payload; ``None`` if the term is not supplied."""
    raw_sem = payload.get("semester", MISSING)
    raw_year = payload.get("academic_year", MISSING)
    if raw_sem is MISSING and raw_year is MISSING:
        return None
    semester = year = None
    if isinstance(raw_sem, str) and raw_sem.strip():
        text = raw_sem.strip()
        parsed = parse_term_label(text)
        if parsed:
            semester, year = parsed
        elif text.capitalize() in SEMESTERS:
            semester = text.capitalize()
        else:
            errors["semester"] = "semester must be Fall, Spring, Summer or a label such as 'Fall 2025'."
            return None
    elif raw_sem is not MISSING:
        errors["semester"] = "semester is required."
        return None
    if isinstance(raw_year, str) and raw_year.strip():
        if not is_valid_academic_year(raw_year.strip()):
            errors["academic_year"] = "academic_year must look like 2025-2026 (consecutive years)."
            return None
        if year and year != raw_year.strip():
            errors["academic_year"] = "academic_year contradicts the semester label."
            return None
        year = raw_year.strip()
    elif raw_year is not MISSING and raw_year not in (None, ""):
        errors["academic_year"] = "academic_year must be a string such as 2025-2026."
        return None
    semester = semester or (existing or {}).get("semester")
    year = year or (existing or {}).get("academic_year")
    if not semester:
        errors["semester"] = "semester is required."
    if not year:
        errors["academic_year"] = "academic_year is required (YYYY-YYYY) when semester is not a label like 'Fall 2025'."
    if errors.get("semester") or errors.get("academic_year"):
        return None
    return semester, year


def _fields(payload: Dict[str, Any], errors: Dict[str, str], *, create: bool, existing=None) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    cid = get_str(payload, "course_id", errors, required=create, max_len=20)
    if cid not in (MISSING, None):
        cid = normalise_course_id(cid)
        if not COURSE_ID_RE.match(cid):
            errors["course_id"] = "course_id must be 2-4 letters followed by 3 digits (e.g. CS401)."
        else:
            out["course_id"] = cid
    name_key = "course_name" if "course_name" in payload else "name"
    name = get_str(payload, name_key, errors, required=create, max_len=120, label="name")
    if name not in (MISSING, None):
        out["course_name"] = name
    elif name is MISSING and create:
        pass
    if "description" in payload:
        desc = payload["description"]
        if desc is None or desc == "":
            out["description"] = None
        elif not isinstance(desc, str) or len(desc) > 1000:
            errors["description"] = "description must be a string of at most 1000 characters."
        else:
            out["description"] = desc.strip()
    dept = get_enum(payload, "department", errors, DEPARTMENTS, required=create)
    if dept not in (MISSING, None):
        out["department"] = dept
    credits = get_int(payload, "credits", errors, required=create, low=1, high=12)
    if credits not in (MISSING, None):
        out["credits"] = credits
    inst = get_str(payload, "instructor", errors, required=create, max_len=100)
    if inst not in (MISSING, None):
        out["instructor"] = inst
    cap = get_int(payload, "maximum_capacity", errors, required=create, low=1, high=1000, aliases=("max_capacity",))
    if cap not in (MISSING, None):
        out["maximum_capacity"] = cap
    active = get_bool(payload, "is_active", errors)
    if active is not MISSING:
        out["is_active"] = active
    term = _term(payload, errors, existing)
    if term:
        out["semester"], out["academic_year"] = term
    elif create and "semester" not in errors and "academic_year" not in errors and "semester" not in payload:
        errors["semester"] = "semester is required."
    return out


def validate_course_create(payload: Any) -> Dict[str, Any]:
    payload = require_object(payload)
    errors: Dict[str, str] = {}
    out = _fields(payload, errors, create=True)
    finish(errors)
    if out.get("description") is None:
        out.pop("description", None)
    out.setdefault("is_active", True)
    return out


def validate_course_update(payload: Any, existing: Dict[str, Any]) -> Tuple[Dict[str, Any], list]:
    payload = require_object(payload)
    errors: Dict[str, str] = {}
    out = _fields(payload, errors, create=False, existing=existing)
    unset = []
    if "description" in out and out["description"] is None:
        out.pop("description")
        unset.append("description")
    finish(errors)
    if not out and not unset:
        finish({"body": "No updatable fields supplied."})
    return out, unset
