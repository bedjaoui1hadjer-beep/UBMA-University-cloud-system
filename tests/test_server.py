"""HTTP layer: health, database status, CORS, request limits, error safety (integration)."""

import socket
import threading

import pytest
from pymongo import MongoClient

from backend.config import load_settings
from backend.server import create_server

ORIGIN = "http://localhost:5501"


def test_health_reports_database(api):
    status, body, _ = api.get("/api/health")
    assert status == 200 and body["status"] == "ok" and body["connected"] is True
    assert body["database"].startswith("ubma_test_") and body["data"]["latency_ms"] >= 0
    status, body, _ = api.get("/api/health/database")
    assert status == 200 and body["data"]["server_version"]


def test_database_endpoint_lists_collections_and_all_twelve_indexes(api, make_student):
    make_student()
    d = api.get("/api/database")[1]["data"]
    assert d["connected"] is True and d["schema_ok"] is True and d["missing_indexes"] == []
    assert {c["name"]: c["documents"] for c in d["collections"]} == {"students": 1, "courses": 0, "enrollments": 0}
    assert len(d["indexes"]) == 12 + 3                       # + the automatic _id index of each collection
    partial = [i for i in d["indexes"] if i["name"] == "uq_enrollments_active_student_course_term"][0]
    assert partial["unique"] and partial["partial_filter"] == {"status": "enrolled"}
    assert all(c["has_validator"] for c in d["collections"])


def test_no_credentials_in_any_response(api, settings):
    for path in ("/api/health", "/api/database", "/api/students/bad", "/api/nope"):
        _, body, hdrs = api.get(path)
        text = str(body) + str(hdrs)
        assert "mongodb://" not in text and "mongodb+srv" not in text
        assert "27018" not in text


def test_preflight_for_allowed_origin(api):
    status, _, h = api.call("OPTIONS", "/api/students", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "PUT", "Access-Control-Request-Headers": "content-type"})
    assert status == 204
    assert h["access-control-allow-origin"] == ORIGIN
    assert "PUT" in h["access-control-allow-methods"] and "DELETE" in h["access-control-allow-methods"]
    assert "content-type" in h["access-control-allow-headers"].lower()


def test_preflight_for_unknown_origin_is_forbidden(api):
    status, body, h = api.call("OPTIONS", "/api/students", headers={"Origin": "http://evil.example"})
    assert status == 403 and "access-control-allow-origin" not in h


def test_simple_requests_carry_cors_only_for_allowed_origins(api):
    _, _, h = api.get("/api/health", headers={"Origin": ORIGIN})
    assert h["access-control-allow-origin"] == ORIGIN and h["vary"] == "Origin"
    _, _, h = api.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in h


def test_errors_also_carry_cors_headers(api):
    _, _, h = api.get("/api/students/STU-2000-9999", headers={"Origin": ORIGIN})
    assert h["access-control-allow-origin"] == ORIGIN


def test_unknown_route_and_method(api):
    assert api.get("/api/unknown")[0] == 404
    assert api.get("/elsewhere")[0] == 404
    status, body, _ = api.call("DELETE", "/api/health")
    assert status == 405 and body["error"] == "METHOD_NOT_ALLOWED"


def test_trailing_slash_and_query_are_tolerated(api):
    assert api.get("/api/students/")[0] == 200


def test_malformed_json_and_non_object_bodies_are_400(api):
    status, body, _ = api.post("/api/students", raw=b"{not json", headers={"Content-Type": "application/json"})
    assert status == 400 and body["error"] == "INVALID_JSON"
    assert api.post("/api/students", raw=b"[1,2]")[0] == 400
    assert api.post("/api/students", raw=b"")[0] == 400


def test_oversized_body_is_413(api):
    status, body, _ = api.post("/api/students", raw=b'{"x":"' + b"a" * 1_100_000 + b'"}')
    assert status == 413 and body["error"] == "PAYLOAD_TOO_LARGE"


def test_error_body_contains_no_stack_trace(api):
    _, body, _ = api.post("/api/courses", {"course_id": 5})
    assert "Traceback" not in str(body) and "File \"" not in str(body)


def test_database_unreachable_gives_503_and_no_secrets():
    s = load_settings({"MONGODB_URI": "mongodb://user:TOPSECRET@127.0.0.1:1/?serverSelectionTimeoutMS=300",
                       "MONGODB_TIMEOUT_MS": "300"})
    client = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=300)
    server = create_server(s, client["nope"], host="127.0.0.1", port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        from .conftest import Api
        a = Api(server.server_address[1])
        for path in ("/api/health", "/api/students", "/api/database", "/api/analytics"):
            status, body, _ = a.get(path)
            assert status == 503, path
            assert "TOPSECRET" not in str(body) and body["error"] == "DATABASE_UNAVAILABLE"
    finally:
        server.shutdown(); server.server_close(); client.close()
