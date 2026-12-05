"""Shared service helpers: pagination, sorting, regex escaping, timestamps."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from ..utils.exceptions import ValidationError

DEFAULT_LIMIT = 1000
MAX_LIMIT = 5000


def now() -> datetime:
    # BSON dates have millisecond precision; truncate so stored and returned values agree.
    n = datetime.now(timezone.utc)
    return n.replace(microsecond=(n.microsecond // 1000) * 1000)


def page_params(query: Dict[str, str]) -> Tuple[int, int]:
    def _int(name, default, low, high):
        raw = query.get(name)
        if raw in (None, ""):
            return default
        if not re.fullmatch(r"\d+", raw):
            raise ValidationError(f"Query parameter '{name}' must be a positive integer.")
        v = int(raw)
        if not low <= v <= high:
            raise ValidationError(f"Query parameter '{name}' must be between {low} and {high}.")
        return v

    return _int("page", 1, 1, 10_000_000), _int("limit", DEFAULT_LIMIT, 1, MAX_LIMIT)


def page_meta(total: int, page: int, limit: int) -> Dict[str, int]:
    return {"total": total, "page": page, "limit": limit, "pages": max(1, -(-total // limit))}


def parse_sort(query: Dict[str, str], mapping: Dict[str, List[str]], default: str) -> List[Tuple[str, int]]:
    """Accept ``sort=name-desc`` (frontend style) or ``sort=name&order=desc``."""
    raw = query.get("sort") or default
    key, _, direction = raw.partition("-")
    direction = direction or query.get("order") or "asc"
    if key not in mapping or direction.lower() not in ("asc", "desc"):
        raise ValidationError(f"Invalid sort. Allowed keys: {', '.join(sorted(mapping))}; order asc|desc.")
    sign = 1 if direction.lower() == "asc" else -1
    return [(f, sign) for f in mapping[key]] + [("_id", 1)]


def contains_regex(text: str) -> Optional[dict]:
    text = (text or "").strip()
    if not text:
        return None
    if len(text) > 100:
        raise ValidationError("Search text is too long (max 100 characters).")
    return {"$regex": re.escape(text), "$options": "i"}


def parse_bool(query: Dict[str, str], name: str) -> Optional[bool]:
    raw = query.get(name)
    if raw in (None, ""):
        return None
    if raw.lower() in ("true", "1"):
        return True
    if raw.lower() in ("false", "0"):
        return False
    raise ValidationError(f"Query parameter '{name}' must be true or false.")
