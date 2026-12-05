"""ObjectId parsing and business-identifier generation."""

from __future__ import annotations

import random
import re
import time
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError

from .exceptions import ConflictError, InvalidIdentifierError

STUDENT_ID_RE = re.compile(r"^STU-[0-9]{4}-[0-9]{4}$")
COURSE_ID_RE = re.compile(r"^[A-Z]{2,4}[0-9]{3}$")
ENROLLMENT_ID_RE = re.compile(r"^ENR-[0-9]{4}-[0-9]{6}$")
_HEX24 = re.compile(r"^[0-9a-fA-F]{24}$")


def parse_object_id(value: str, label: str = "identifier") -> ObjectId:
    if not isinstance(value, str) or not _HEX24.match(value):
        raise InvalidIdentifierError(f"Invalid {label}.")
    try:
        return ObjectId(value)
    except InvalidId:
        raise InvalidIdentifierError(f"Invalid {label}.") from None


def lookup_filter(ident: str, business_re: "re.Pattern[str]", business_field: str, label: str) -> dict:
    """Build a find filter from a path identifier: business key or 24-hex ``_id``."""
    ident = (ident or "").strip()
    if business_re.match(ident):
        return {business_field: ident}
    if business_field == "course_id" and business_re.match(ident.upper()):
        return {business_field: ident.upper()}
    if _HEX24.match(ident):
        return {"_id": ObjectId(ident)}
    raise InvalidIdentifierError(f"Invalid {label} identifier.")


def next_business_id(collection, field: str, prefix: str, width: int, now: datetime = None) -> str:
    """Next ``PREFIX-YYYY-NNNN`` for the current year (max existing + 1)."""
    year = (now or datetime.now(timezone.utc)).year
    stem = f"{prefix}-{year}-"
    last = collection.find_one(
        {field: {"$regex": f"^{re.escape(stem)}"}}, {field: 1}, sort=[(field, -1)]
    )
    number = int(last[field][len(stem):]) + 1 if last else 1
    if number >= 10 ** width:
        raise ConflictError(f"The {prefix} sequence for {year} is exhausted.", code="ID_SEQUENCE_EXHAUSTED")
    return f"{stem}{number:0{width}d}"


def insert_with_generated_id(collection, doc: dict, field: str, prefix: str, width: int, attempts: int = 40):
    """Insert ``doc`` generating ``doc[field]``; retry on a business-key collision.

    Other duplicate-key errors (email, active-enrollment index...) are re-raised to the caller.
    """
    for attempt in range(attempts):
        doc[field] = next_business_id(collection, field, prefix, width)
        try:
            collection.insert_one(doc)
            return doc
        except DuplicateKeyError as exc:
            pattern = (exc.details or {}).get("keyPattern") or {}
            if field not in pattern:
                raise
            doc.pop("_id", None)
            time.sleep(random.uniform(0, 0.02))
    raise ConflictError("Could not allocate a unique identifier; please retry.", code="ID_ALLOCATION_FAILED")
