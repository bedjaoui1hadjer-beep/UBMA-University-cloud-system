"""Shared fixtures.

Integration tests need a MongoDB server. Point ``TEST_MONGODB_URI`` at a LOCAL or throw-away
server (never the production Atlas cluster); each run creates a temporary database named
``ubma_test_<random>`` and drops it afterwards. Without ``TEST_MONGODB_URI`` the integration
tests are skipped (unit tests still run).
"""

from __future__ import annotations

import http.client
import json
import os
import threading
import uuid
from typing import Any, Dict, Optional, Tuple

import pytest
from pymongo import MongoClient

from backend.config import load_settings
from backend.schema import COLLECTIONS, ensure_schema
from backend.server import create_server

TEST_ORIGIN = "http://localhost:5501"


@pytest.fixture(scope="session")
def mongo_client():
    uri = os.environ.get("TEST_MONGODB_URI")
    if not uri:
        pytest.skip("TEST_MONGODB_URI not set: integration tests skipped (see README, 'Running the tests').")
    if uri == os.environ.get("MONGODB_URI"):
        pytest.skip("TEST_MONGODB_URI equals MONGODB_URI (production); refusing to run destructive tests.")
    client = MongoClient(uri, serverSelectionTimeoutMS=3000, tz_aware=True)
    try:
        client.admin.command("ping")
    except Exception:
        pytest.skip("TEST_MONGODB_URI is set but the server is unreachable.")
    yield client
    client.close()


@pytest.fixture(scope="session")
def test_db(mongo_client):
    name = f"ubma_test_{uuid.uuid4().hex[:10]}"
    assert name.startswith("ubma_test_")
    db = mongo_client[name]
    ensure_schema(db)
    yield db
    mongo_client.drop_database(name)


@pytest.fixture()
def db(test_db):
    for c in COLLECTIONS:
        test_db[c].delete_many({})
    return test_db


@pytest.fixture(scope="session")
def settings(mongo_client):
    return load_settings({"MONGODB_URI": os.environ["TEST_MONGODB_URI"], "MONGODB_DATABASE": "ubma_test_x"})


class Api:
    def __init__(self, port: int):
        self.port = port

    def call(self, method: str, path: str, body: Any = None, headers: Optional[Dict[str, str]] = None,
             raw: Optional[bytes] = None) -> Tuple[int, Any, Dict[str, str]]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        hdrs = dict(headers or {})
        payload = raw
        if body is not None:
            payload = json.dumps(body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        if payload is not None:
            hdrs["Content-Length"] = str(len(payload))
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        out = json.loads(data) if data else None
        h = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, out, h

    def get(self, path, **kw): return self.call("GET", path, **kw)
    def post(self, path, body=None, **kw): return self.call("POST", path, body, **kw)
    def put(self, path, body=None, **kw): return self.call("PUT", path, body, **kw)
    def delete(self, path, **kw): return self.call("DELETE", path, **kw)


@pytest.fixture()
def api(db, settings):
    server = create_server(settings, db, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield Api(server.server_address[1])
    server.shutdown()
    server.server_close()


# ---- factories --------------------------------------------------------------------------

def student_payload(**over) -> Dict[str, Any]:
    n = uuid.uuid4().hex[:8]
    base = {"first_name": "Amina", "last_name": "Benali", "email": f"amina.{n}@univ-annaba.dz",
            "date_of_birth": "2002-04-17", "department": "Computer Science", "academic_year": 4,
            "gpa": 3.62, "enrollment_date": "2021-09-15", "is_active": True}
    base.update(over)
    return base


def course_payload(**over) -> Dict[str, Any]:
    n = uuid.uuid4().int % 900 + 100
    base = {"course_id": f"CS{n}", "name": "Advanced Databases", "department": "Computer Science",
            "instructor": "Dr. Karim Haddad", "credits": 6, "semester": "Fall 2025", "max_capacity": 40}
    base.update(over)
    return base


@pytest.fixture()
def make_student(api):
    def _make(**over):
        status, body, _ = api.post("/api/students", student_payload(**over))
        assert status == 201, body
        return body["data"]
    return _make


@pytest.fixture()
def make_course(api):
    def _make(**over):
        status, body, _ = api.post("/api/courses", course_payload(**over))
        assert status == 201, body
        return body["data"]
    return _make
