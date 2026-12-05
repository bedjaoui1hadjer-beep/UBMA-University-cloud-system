"""Small validation helpers shared by the entity validators.

Every helper records problems in an ``errors`` dict (field -> message) so that one request
reports all of its problems at once; the caller raises ``ValidationError`` when non-empty.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional

from ..utils.exceptions import ValidationError

MISSING = object()


def require_object(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")
    return payload


def finish(errors: Dict[str, str]) -> None:
    if errors:
        raise ValidationError("Validation failed.", details={"fields": errors})


def get_str(payload, field, errors, *, required=False, min_len=1, max_len=None, lower=False,
            pattern: Optional["re.Pattern[str]"] = None, upper=False, label=None):
    value = payload.get(field, MISSING)
    if value is MISSING or value is None or (isinstance(value, str) and value.strip() == "" and not required):
        if required and (value is MISSING or value is None or value == ""):
            errors[field] = f"{label or field} is required."
        return MISSING if value is MISSING else None
    if not isinstance(value, str):
        errors[field] = f"{label or field} must be a string."
        return MISSING
    value = value.strip()
    if lower:
        value = value.lower()
    if upper:
        value = value.upper()
    if len(value) < min_len:
        errors[field] = f"{label or field} is required." if required else f"{label or field} is too short."
        return MISSING
    if max_len is not None and len(value) > max_len:
        errors[field] = f"{label or field} must be at most {max_len} characters."
        return MISSING
    if pattern is not None and not pattern.match(value):
        errors[field] = f"{label or field} has an invalid format."
        return MISSING
    return value


def get_int(payload, field, errors, *, required=False, low=None, high=None, aliases: Iterable[str] = ()):
    key, value = field, payload.get(field, MISSING)
    for alias in aliases:
        if value is MISSING and alias in payload:
            key, value = alias, payload[alias]
    if value is MISSING or value is None or value == "":
        if required:
            errors[field] = f"{field} is required."
        return MISSING if value is MISSING else None
    if isinstance(value, bool):
        errors[field] = f"{field} must be an integer."
        return MISSING
    if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
        value = int(value.strip())
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        errors[field] = f"{field} must be an integer."
        return MISSING
    if (low is not None and value < low) or (high is not None and value > high):
        errors[field] = f"{field} must be between {low} and {high}."
        return MISSING
    return value


def get_number(payload, field, errors, *, low=None, high=None):
    value = payload.get(field, MISSING)
    if value is MISSING or value is None or value == "":
        return MISSING if value is MISSING else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                errors[field] = f"{field} must be a number."
                return MISSING
        else:
            errors[field] = f"{field} must be a number."
            return MISSING
    value = float(value)
    if not math.isfinite(value):
        errors[field] = f"{field} must be a finite number."
        return MISSING
    if (low is not None and value < low) or (high is not None and value > high):
        errors[field] = f"{field} must be between {low} and {high}."
        return MISSING
    return round(value, 2)


def get_bool(payload, field, errors):
    value = payload.get(field, MISSING)
    if value is MISSING or value is None:
        return MISSING
    if not isinstance(value, bool):
        errors[field] = f"{field} must be true or false."
        return MISSING
    return value


def get_enum(payload, field, errors, allowed, *, required=False, aliases: Iterable[str] = ()):
    value = payload.get(field, MISSING)
    if value is MISSING or value is None or value == "":
        if required:
            errors[field] = f"{field} is required."
        return MISSING if value is MISSING else None
    if not isinstance(value, str) or value not in allowed:
        errors[field] = f"{field} must be one of: {', '.join(allowed)}."
        return MISSING
    return value


def get_date(payload, field, errors, *, required=False, keep_time=False):
    """Accept ``YYYY-MM-DD`` or an ISO datetime. Returns an aware UTC datetime."""
    value = payload.get(field, MISSING)
    if value is MISSING or value is None or value == "":
        if required:
            errors[field] = f"{field} is required."
        return MISSING if value is MISSING else None
    if not isinstance(value, str):
        errors[field] = f"{field} must be a date (YYYY-MM-DD)."
        return MISSING
    text = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            parsed = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        else:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
            if not keep_time:
                parsed = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
    except ValueError:
        errors[field] = f"{field} must be a valid date (YYYY-MM-DD)."
        return MISSING
    if parsed.year < 1900 or parsed.year > 2200:
        errors[field] = f"{field} is out of range."
        return MISSING
    return parsed
