
"""Validation rules for student payloads (docs/database_design.md, section 2.2)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, Tuple

from ..schema import DEPARTMENTS
from ..utils.identifiers import STUDENT_ID_RE
from .common import MISSING, finish, get_bool, get_date, get_enum, get_int, get_number, get_str, require_object

EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+([.][a-z0-9-]+)*[.][a-z]{2,}$")
GENDERS = ["male", "female", "other"]
MIN_AGE, MAX_AGE = 14, 100


def _fields(payload: Dict[str, Any], errors: Dict[str, str], *, create: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    req = create

    for field, kw in (("first_name", {"max_len": 50}), ("last_name", {"max_len": 50})):
        v = get_str(payload, field, errors, required=req, **kw)
        if v is not MISSING and v is not None:
            out[field] = v

    email = get_str(payload, "email", errors, required=req, max_len=254, lower=True)
    if email not in (MISSING, None):
        if not EMAIL_RE.match(email):
            errors["email"] = "email has an invalid format."
        else:
            out["email"] = email

    dob = get_date(payload, "date_of_birth", errors, required=req)
    if dob not in (MISSING, None):
        age = (datetime.now(timezone.utc) - dob).days / 365.25
        if dob > datetime.now(timezone.utc) or age < MIN_AGE or age > MAX_AGE:
            errors["date_of_birth"] = f"date_of_birth gives an implausible age (expected {MIN_AGE}-{MAX_AGE})."
        else:
            out["date_of_birth"] = dob

    dept = get_enum(payload, "department", errors, DEPARTMENTS, required=req)
    if dept not in (MISSING, None):
        out["department"] = dept

    year = get_int(payload, "academic_year", errors, required=req, low=1, high=5)
    if year not in (MISSING, None):
        out["academic_year"] = year

    enr = get_date(payload, "enrollment_date", errors)
    if enr not in (MISSING, None):
        out["enrollment_date"] = enr

    active = get_bool(payload, "is_active", errors)
    if active is not MISSING:
        out["is_active"] = active

    sid = get_str(payload, "student_id", errors, upper=True, pattern=STUDENT_ID_RE, label="student_id")
    if sid not in (MISSING, None):
        out["student_id"] = sid

    if payload.get("gender") not in (MISSING, None, ""):
        g = get_enum(payload, "gender", errors, GENDERS)
        if g not in (MISSING, None):
            out["gender"] = g

    return out


def validate_student_create(payload: Any) -> Dict[str, Any]:
    payload = require_object(payload)
    errors: Dict[str, str] = {}
    out = _fields(payload, errors, create=True)

    gpa = get_number(payload, "gpa", errors, low=0, high=20)

    finish(errors)

    if gpa not in (MISSING, None):
        out["gpa"] = gpa

    out.setdefault("is_active", True)
    return out


def validate_student_update(payload: Any) -> Tuple[Dict[str, Any], list]:
    """Partial update: returns (fields to set, fields to unset). ``gpa: null`` unsets the GPA."""

    payload = require_object(payload)
    errors: Dict[str, str] = {}
    out = _fields(payload, errors, create=False)
    unset = []

    gpa = get_number(payload, "gpa", errors, low=0, high=20)

    if gpa is None:
        unset.append("gpa")
    elif gpa is not MISSING:
        out["gpa"] = gpa

    if "gender" in payload and payload["gender"] in (None, ""):
        unset.append("gender")

    finish(errors)

    if not out and not unset:
        finish({"body": "No updatable fields supplied."})

    return out, unset
