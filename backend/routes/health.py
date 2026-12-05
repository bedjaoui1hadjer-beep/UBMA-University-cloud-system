"""Routes for database and server health checks."""

from __future__ import annotations

from pymongo.errors import PyMongoError

from .. import database
from ..utils.exceptions import ServiceUnavailableError
from ..utils.responses import ApiResponse
from ..utils.routing import Request, route


def _status(req: Request) -> dict:
    try:
        info = database.ping(req.db)
    except PyMongoError:
        raise ServiceUnavailableError("The database is unreachable.") from None
    return {
        "status": "ok", "api": "up", "connected": True,
        "database": req.db.name, "latency_ms": info["latency_ms"],
        "latency": f"{info['latency_ms']} ms", "server_version": info["server_version"],
    }


def health(req: Request) -> ApiResponse:
    """API availability + MongoDB connectivity. 503 when the database cannot be reached."""
    data = _status(req)
    return ApiResponse(200, {"data": data, **data})


def health_database(req: Request) -> ApiResponse:
    data = _status(req)
    return ApiResponse(200, {"data": data})


ROUTES = [route("GET", "/api/health", health), route("GET", "/api/health/database", health_database)]
