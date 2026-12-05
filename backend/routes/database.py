"""Routes for the Database view: connection status, collections and indexes (no credentials)."""

from __future__ import annotations

from pymongo.errors import PyMongoError

from .. import database as dbmod
from ..schema import COLLECTIONS, expected_index_names
from ..utils.exceptions import ServiceUnavailableError
from ..utils.responses import ok
from ..utils.routing import Request, route


def info(req: Request):
    try:
        ping = dbmod.ping(req.db)
        collections = dbmod.collection_report(req.db, COLLECTIONS)
    except PyMongoError:
        raise ServiceUnavailableError("The database is unreachable.") from None
    expected = expected_index_names()
    missing = []
    indexes = []
    for c in collections:
        have = {i["name"] for i in c["indexes"]}
        missing += [f"{c['name']}.{n}" for n in expected[c["name"]] if n not in have]
        indexes += c["indexes"]
    return ok({
        "connected": True,
        "database": req.db.name,
        "provider": "MongoDB Atlas",
        "server_version": ping["server_version"],
        "latency_ms": ping["latency_ms"],
        "latency": f"{ping['latency_ms']} ms",
        "collections": [{k: v for k, v in c.items() if k != "indexes"} for c in collections],
        "indexes": indexes,
        "missing_indexes": missing,
        "schema_ok": not missing and all(c.get("exists") and c.get("has_validator") for c in collections),
    })


ROUTES = [route("GET", "/api/database", info)]
