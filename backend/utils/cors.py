"""CORS handling for the static frontend (development origin: http://localhost:5501)."""

from __future__ import annotations

from typing import Dict, Iterable, Optional

ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
ALLOWED_HEADERS = "Content-Type, Accept"
PREFLIGHT_MAX_AGE = "600"


def is_origin_allowed(origin: Optional[str], allowed: Iterable[str]) -> bool:
    if not origin:
        return False
    allowed = tuple(allowed)
    return "*" in allowed or origin.rstrip("/") in allowed


def cors_headers(origin: Optional[str], allowed: Iterable[str], *, preflight: bool = False) -> Dict[str, str]:
    """Headers for ``origin``; empty when the origin is absent or not allowed.

    The origin is echoed back (never ``*`` with credentials) and ``Vary: Origin`` is set so
    caches keep per-origin variants.
    """
    headers: Dict[str, str] = {"Vary": "Origin"}
    if not is_origin_allowed(origin, allowed):
        return headers
    headers["Access-Control-Allow-Origin"] = origin  # type: ignore[assignment]
    if preflight:
        headers["Access-Control-Allow-Methods"] = ALLOWED_METHODS
        headers["Access-Control-Allow-Headers"] = ALLOWED_HEADERS
        headers["Access-Control-Max-Age"] = PREFLIGHT_MAX_AGE
    return headers
