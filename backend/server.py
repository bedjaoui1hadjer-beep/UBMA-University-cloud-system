"""HTTP server entry point: starts the http.server instance and delegates requests to the routers.

Run with ``python -m backend.server`` from the project root.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, unquote, urlsplit

from pymongo.errors import (ConnectionFailure, DuplicateKeyError, NetworkTimeout, PyMongoError,
                            ServerSelectionTimeoutError, WriteError)

from . import database
from .config import ConfigError, Settings, get_settings
from .routes import build_routes
from .utils.cors import cors_headers, is_origin_allowed
from .utils.exceptions import (ApiError, ConflictError, MethodNotAllowedError, NotFoundError,
                               PayloadTooLargeError, ServiceUnavailableError, ValidationError)
from .utils.responses import ApiResponse, encode, error_body, error_response
from .utils.routing import Request, Route

log = logging.getLogger("ubma.api")
BODY_METHODS = ("POST", "PUT", "PATCH")


def translate_exception(exc: BaseException) -> ApiError:
    """Map driver/unknown exceptions to safe API errors (no stack traces, no secrets)."""
    if isinstance(exc, ApiError):
        return exc
    if isinstance(exc, (ServerSelectionTimeoutError, ConnectionFailure, NetworkTimeout)):
        log.error("Database unavailable: %s", type(exc).__name__)
        return ServiceUnavailableError("The database is temporarily unavailable. Please retry.")
    if isinstance(exc, DuplicateKeyError):
        return ConflictError("A record with the same unique value already exists.", code="DUPLICATE_KEY")
    if isinstance(exc, WriteError) and exc.code == 121:
        # The application validators passed but the database validator refused: this is a defect.
        log.error("Document validation (code 121) rejected a write: %s", exc.details)
        err = ApiError("The server produced an invalid record. This has been logged.")
        err.code = "SCHEMA_VALIDATION_FAILED"
        return err
    if isinstance(exc, PyMongoError):
        log.exception("Unexpected database error")
        return ApiError("A database error occurred.", code="DATABASE_ERROR")
    log.exception("Unhandled error")
    return ApiError("An unexpected server error occurred.")


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128  # default of 5 resets connections under bursts of concurrent requests

    def __init__(self, address: Tuple[str, int], settings: Settings, db) -> None:
        self.settings = settings
        self.db = db
        self.routes: List[Route] = build_routes()
        super().__init__(address, ApiHandler)


class ApiHandler(BaseHTTPRequestHandler):
    server: ApiServer
    server_version = "UBMA-API/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    # -- plumbing ---------------------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # route access logs through logging
        log.info("%s - %s", self.address_string(), fmt % args)

    def _send(self, response: ApiResponse, origin: Optional[str]) -> None:
        payload = b"" if response.status == 204 or response.body is None else encode(response.body)
        self.send_response(response.status)
        headers = {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            **cors_headers(origin, self.server.settings.cors_origins),
            **response.headers,
        }
        if payload:
            headers["Content-Type"] = "application/json; charset=utf-8"
        headers["Content-Length"] = str(len(payload))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD" and payload:
            self.wfile.write(payload)

    def _read_body(self) -> Optional[Dict[str, Any]]:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ValidationError("Content-Length header is required for this request.")
        if not raw_len.isdigit():
            raise ValidationError("Invalid Content-Length header.")
        length = int(raw_len)
        if length > self.server.settings.max_body_bytes:
            # Drain a bounded amount so the client can read our 413 instead of a reset connection.
            remaining = min(length, 8 * self.server.settings.max_body_bytes)
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise PayloadTooLargeError("Request body is too large.")
        if length == 0:
            raise ValidationError("Request body must be a JSON object.")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValidationError("Request body is not valid JSON.", code="INVALID_JSON") from None

    def _preflight(self, origin: Optional[str]) -> ApiResponse:
        if not is_origin_allowed(origin, self.server.settings.cors_origins):
            return ApiResponse(403, error_body("CORS_FORBIDDEN", "Origin not allowed."))
        return ApiResponse(204, None, cors_headers(origin, self.server.settings.cors_origins, preflight=True))

    def _match(self, method: str, path: str) -> Tuple[Optional[Route], Dict[str, str], bool]:
        path_matched = False
        for r in self.server.routes:
            m = r.pattern.match(path)
            if m:
                path_matched = True
                if r.method == method:
                    return r, {k: unquote(v) for k, v in m.groupdict().items()}, True
        return None, {}, path_matched

    def _handle(self, method: str) -> None:
        origin = self.headers.get("Origin")
        try:
            parts = urlsplit(self.path)
            path = re.sub(r"/+$", "", parts.path) or "/"
            if method == "OPTIONS":
                return self._send(self._preflight(origin), origin)
            route_, params, path_matched = self._match(method, path)
            if route_ is None:
                if path_matched:
                    raise MethodNotAllowedError("Method not allowed for this resource.")
                raise NotFoundError("Resource not found.", code="ROUTE_NOT_FOUND")
            body = self._read_body() if method in BODY_METHODS else None
            query = {k: v for k, v in parse_qsl(parts.query, keep_blank_values=False)}
            req = Request(method, path, params, query, body, dict(self.headers), self.server.settings, self.server.db)
            self._send(route_.handler(req), origin)
        except BaseException as exc:  # noqa: BLE001 - last line of defence, never leak details
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            self._send(error_response(translate_exception(exc)), origin)

    def do_GET(self): self._handle("GET")
    def do_POST(self): self._handle("POST")
    def do_PUT(self): self._handle("PUT")
    def do_PATCH(self): self._handle("PATCH")
    def do_DELETE(self): self._handle("DELETE")
    def do_OPTIONS(self): self._handle("OPTIONS")


def create_server(settings: Settings, db, host: Optional[str] = None, port: Optional[int] = None) -> ApiServer:
    return ApiServer((host or settings.host, settings.port if port is None else port), settings, db)


def main() -> int:
    try:
        settings = get_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db = database.get_db(settings)  # one shared, pooled MongoClient for the whole process
    server = create_server(settings, db)
    log.info("API listening on http://%s:%s (database: %s)", settings.host, settings.port, settings.database_name)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Shutting down")
    finally:
        server.server_close()
        database.close_client()
    return 0


if __name__ == "__main__":
    sys.exit(main())
