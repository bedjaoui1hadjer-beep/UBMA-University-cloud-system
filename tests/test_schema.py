"""Schema setup: validators, 12 indexes, idempotency, legacy-data safety (integration)."""

import uuid
from datetime import datetime, timezone

import pytest
from pymongo.errors import WriteError

from backend.schema import COLLECTIONS, ensure_schema, expected_index_names, inspect_database, verify_schema


@pytest.fixture()
def fresh(mongo_client):
    name = f"ubma_test_{uuid.uuid4().hex[:10]}"
    yield mongo_client[name]
    mongo_client.drop_database(name)


def test_setup_creates_collections_validators_and_twelve_indexes(fresh):
    result = ensure_schema(fresh)
    assert all(not r["problems"] for r in result.values())
    assert verify_schema(fresh) == []
    names = {c: {i["name"] for i in fresh[c].list_indexes()} - {"_id_"} for c in COLLECTIONS}
    assert sum(len(v) for v in names.values()) == 12
    assert names == {c: set(v) for c, v in expected_index_names().items()}
    opts = {c["name"]: c["options"] for c in fresh.list_collections()}
    assert all(o["validationLevel"] == "strict" and o["validationAction"] == "error" for o in opts.values())


def test_setup_is_idempotent_and_keeps_data(fresh):
    ensure_schema(fresh)
    now = datetime.now(timezone.utc)
    fresh.students.insert_one({"student_id": "STU-2025-0001", "first_name": "A", "last_name": "B",
                               "email": "a@b.dz", "date_of_birth": now, "department": "Physics", "academic_year": 1,
                               "enrollment_date": now, "is_active": True, "created_at": now, "updated_at": now})
    second = ensure_schema(fresh)
    assert fresh.students.count_documents({}) == 1
    assert all(a.startswith("update validator") for r in second.values() for a in r["actions"])  # no index re-created
    assert sum(len(list(fresh[c].list_indexes())) - 1 for c in COLLECTIONS) == 12


def test_database_validator_rejects_invalid_documents(fresh):
    ensure_schema(fresh)
    now = datetime.now(timezone.utc)
    good = {"student_id": "STU-2025-0001", "first_name": "A", "last_name": "B", "email": "a@b.dz",
            "date_of_birth": now, "department": "Physics", "academic_year": 1, "enrollment_date": now,
            "is_active": True, "created_at": now, "updated_at": now}
    for bad in ({**good, "gpa": 5}, {**good, "department": "Law"}, {**good, "academic_year": 2.5},
                {**good, "email": "UPPER@B.DZ"}, {**good, "extra_field": 1},
                {k: v for k, v in good.items() if k != "email"}):
        with pytest.raises(WriteError) as exc:
            fresh.students.insert_one(dict(bad))
        assert exc.value.code == 121
    assert fresh.students.count_documents({}) == 0
    fresh.students.insert_one(dict(good))
    fresh.students.insert_one({**good, "student_id": "STU-2025-0002", "email": "b@b.dz", "gpa": 4})   # int gpa ok


def test_legacy_collection_is_reported_and_left_untouched(fresh):
    fresh.students.insert_many([{"student_id": "STU001", "first_name": "Amine", "level": "Master 1"}])
    fresh.students.create_index("department")           # an index that is not in the design
    state = inspect_database(fresh)
    assert state["students"]["nonconforming_documents"] == 1 and state["students"]["unexpected_indexes"]
    result = ensure_schema(fresh)
    assert result["students"]["skipped"] is True and result["students"]["problems"]
    assert "validator" not in fresh.students.options()   # untouched
    assert fresh.students.count_documents({}) == 1
    assert result["courses"]["skipped"] is False and "validator" in fresh.courses.options()


def test_unexpected_indexes_dropped_only_on_request(fresh):
    ensure_schema(fresh)
    fresh.courses.create_index("credits", name="legacy_credits")
    r = ensure_schema(fresh)
    assert any("legacy_credits" in p for p in r["courses"]["problems"])
    assert "legacy_credits" in {i["name"] for i in fresh.courses.list_indexes()}
    ensure_schema(fresh, drop_unexpected_indexes=True)
    assert "legacy_credits" not in {i["name"] for i in fresh.courses.list_indexes()}


def test_importing_backend_modules_has_no_side_effects(mongo_client):
    before = set(mongo_client.list_database_names())
    import importlib, backend.server, backend.database, backend.schema, backend.routes
    for m in (backend.server, backend.database, backend.schema, backend.routes):
        importlib.reload(m)
    assert set(mongo_client.list_database_names()) == before
