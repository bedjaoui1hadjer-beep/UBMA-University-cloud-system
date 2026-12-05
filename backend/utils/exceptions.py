"""API exceptions. Each carries an HTTP status, a stable machine code and a safe message."""

from __future__ import annotations

from typing import Any, Dict, Optional


class ApiError(Exception):
    status = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, *, code: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details = details or {}


class ValidationError(ApiError):
    status = 400
    code = "VALIDATION_ERROR"


class InvalidIdentifierError(ApiError):
    status = 400
    code = "INVALID_IDENTIFIER"


class NotFoundError(ApiError):
    status = 404
    code = "NOT_FOUND"


class MethodNotAllowedError(ApiError):
    status = 405
    code = "METHOD_NOT_ALLOWED"


class ConflictError(ApiError):
    status = 409
    code = "CONFLICT"


class PayloadTooLargeError(ApiError):
    status = 413
    code = "PAYLOAD_TOO_LARGE"


class UnprocessableError(ApiError):
    status = 422
    code = "UNPROCESSABLE"


class ServiceUnavailableError(ApiError):
    status = 503
    code = "DATABASE_UNAVAILABLE"
