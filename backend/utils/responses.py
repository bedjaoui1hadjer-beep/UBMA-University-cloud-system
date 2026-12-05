"""Helpers for building JSON responses and HTTP status codes.

Envelope used everywhere (the frontend reads ``data`` and, on errors, ``message``)::

    success: {"data": ..., "meta": {...}}      (meta only on lists)
    failure: {"success": false, "error": "<CODE>", "message": "<text>", "details": {...}}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from .exceptions import ApiError


@dataclass
class ApiResponse:
    status: int = 200
    body: Any = None
    headers: Dict[str, str] = field(default_factory=dict)


def ok(data: Any, meta: Optional[Dict[str, Any]] = None, status: int = 200) -> ApiResponse:
    body: Dict[str, Any] = {"data": data}
    if meta is not None:
        body["meta"] = meta
    return ApiResponse(status, body)


def created(data: Any) -> ApiResponse:
    return ApiResponse(201, {"data": data})


def no_content() -> ApiResponse:
    return ApiResponse(204, None)


def error_body(code: str, message: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    body: Dict[str, Any] = {"success": False, "error": code, "message": message}
    if details:
        body["details"] = details
    return body


def error_response(exc: ApiError) -> ApiResponse:
    return ApiResponse(exc.status, error_body(exc.code, exc.message, exc.details))


def encode(body: Any) -> bytes:
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
