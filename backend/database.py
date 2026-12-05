"""Database layer: manages the MongoDB Atlas connection through PyMongo.

One :class:`~pymongo.MongoClient` (thread-safe, with a connection pool) is shared by the
whole process. Importing this module does not connect, create collections or insert data.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from .config import Settings

_client: Optional[MongoClient] = None
_client_key: Optional[tuple] = None
_lock = threading.Lock()


def make_client(settings: Settings) -> MongoClient:
    """Create a configured client (lazy: no network I/O until the first operation)."""
    return MongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=settings.server_selection_timeout_ms,
        maxPoolSize=settings.max_pool_size,
        appname="ubma-university-cloud",
        tz_aware=True,
    )


def get_client(settings: Settings) -> MongoClient:
    """Return the shared client, creating it once per distinct URI."""
    global _client, _client_key
    key = (settings.mongodb_uri, settings.max_pool_size, settings.server_selection_timeout_ms)
    with _lock:
        if _client is None or _client_key != key:
            if _client is not None:
                _client.close()
            _client = make_client(settings)
            _client_key = key
        return _client


def get_db(settings: Settings) -> Database:
    return get_client(settings)[settings.database_name]


def close_client() -> None:
    global _client, _client_key
    with _lock:
        if _client is not None:
            _client.close()
        _client, _client_key = None, None


def ping(db: Database) -> Dict[str, Any]:
    """Run ``ping``; return latency and server version. Raises PyMongoError if unreachable."""
    start = time.perf_counter()
    db.client.admin.command("ping")
    latency = round((time.perf_counter() - start) * 1000, 1)
    version = None
    try:
        version = db.client.server_info().get("version")
    except PyMongoError:
        pass
    return {"latency_ms": latency, "server_version": version}


def collection_report(db: Database, expected_collections: List[str]) -> List[Dict[str, Any]]:
    """Per-collection counts, sizes, validator presence and indexes (no credentials)."""
    existing = {c["name"]: c for c in db.list_collections()}
    report = []
    for name in expected_collections:
        info = existing.get(name)
        if info is None:
            report.append({"name": name, "exists": False, "documents": 0, "indexes": []})
            continue
        coll = db[name]
        size = storage = None
        try:
            stats = db.command("collStats", name)
            size, storage = stats.get("size"), stats.get("storageSize")
        except PyMongoError:
            pass
        indexes = []
        for idx in coll.list_indexes():
            indexes.append(
                {
                    "collection": name,
                    "name": idx["name"],
                    "keys": dict(idx["key"]),
                    "unique": bool(idx.get("unique", False)),
                    "partial_filter": idx.get("partialFilterExpression"),
                }
            )
        options = info.get("options", {})
        report.append(
            {
                "name": name,
                "exists": True,
                "documents": coll.estimated_document_count(),
                "size_bytes": size,
                "storage_bytes": storage,
                "has_validator": "validator" in options,
                "validation_level": options.get("validationLevel"),
                "validation_action": options.get("validationAction"),
                "indexes": indexes,
            }
        )
    return report
