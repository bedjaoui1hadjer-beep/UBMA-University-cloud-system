"""Schema definitions (validators + indexes) from docs/database_design.md, sections 6.2 and 7.2.

Kept as data so ``database.py`` stays short. :func:`ensure_schema` is only called from the
explicit setup script, never on import or on server start.
"""

from __future__ import annotations

from typing import Any, Dict, List

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import OperationFailure, PyMongoError

DEPARTMENTS = [
    "Computer Science", "Mathematics", "Physics",
    "Electrical Engineering", "Chemistry", "Biology",
]
SEMESTER_ENUM = ["Fall", "Spring", "Summer"]
STATUSES = ["enrolled", "completed", "dropped", "failed"]
COLLECTIONS = ["students", "courses", "enrollments"]

STUDENTS_VALIDATOR: Dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "title": "students",
        "required": ["student_id", "first_name", "last_name", "email", "date_of_birth",
                     "department", "academic_year", "enrollment_date", "is_active",
                     "created_at", "updated_at"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "objectId"},
            "student_id": {"bsonType": "string", "pattern": "^STU-[0-9]{4}-[0-9]{4}$"},
            "first_name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
            "last_name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
            "email": {"bsonType": "string", "maxLength": 254,
                      "pattern": "^[a-z0-9._%+-]+@[a-z0-9-]+([.][a-z0-9-]+)*[.][a-z]{2,}$"},
            "date_of_birth": {"bsonType": "date"},
            "gender": {"enum": ["male", "female", "other"]},
            "department": {"enum": DEPARTMENTS},
            "academic_year": {"bsonType": "int", "minimum": 1, "maximum": 5},
            "gpa": {"bsonType": "number", "minimum": 0, "maximum": 4},
            "enrollment_date": {"bsonType": "date"},
            "is_active": {"bsonType": "bool"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        },
    }
}

COURSES_VALIDATOR: Dict[str, Any] = {
    "$and": [
        {
            "$jsonSchema": {
                "bsonType": "object",
                "title": "courses",
                "required": ["course_id", "course_name", "department", "credits", "instructor",
                             "maximum_capacity", "enrolled_count", "semester", "academic_year",
                             "is_active", "created_at", "updated_at"],
                "additionalProperties": False,
                "properties": {
                    "_id": {"bsonType": "objectId"},
                    "course_id": {"bsonType": "string", "pattern": "^[A-Z]{2,4}[0-9]{3}$"},
                    "course_name": {"bsonType": "string", "minLength": 1, "maxLength": 120},
                    "description": {"bsonType": "string", "maxLength": 1000},
                    "department": {"enum": DEPARTMENTS},
                    "credits": {"bsonType": "int", "minimum": 1, "maximum": 12},
                    "instructor": {"bsonType": "string", "minLength": 1, "maxLength": 100},
                    "maximum_capacity": {"bsonType": "int", "minimum": 1, "maximum": 1000},
                    "enrolled_count": {"bsonType": "int", "minimum": 0},
                    "semester": {"enum": SEMESTER_ENUM},
                    "academic_year": {"bsonType": "string", "pattern": "^[0-9]{4}-[0-9]{4}$"},
                    "is_active": {"bsonType": "bool"},
                    "created_at": {"bsonType": "date"},
                    "updated_at": {"bsonType": "date"},
                },
            }
        },
        {"$expr": {"$lte": ["$enrolled_count", "$maximum_capacity"]}},
    ]
}

ENROLLMENTS_VALIDATOR: Dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "title": "enrollments",
        "required": ["enrollment_id", "student_ref", "course_ref", "enrollment_date",
                     "semester", "academic_year", "status", "created_at", "updated_at"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "objectId"},
            "enrollment_id": {"bsonType": "string", "pattern": "^ENR-[0-9]{4}-[0-9]{6}$"},
            "student_ref": {"bsonType": "objectId"},
            "course_ref": {"bsonType": "objectId"},
            "enrollment_date": {"bsonType": "date"},
            "semester": {"enum": SEMESTER_ENUM},
            "academic_year": {"bsonType": "string", "pattern": "^[0-9]{4}-[0-9]{4}$"},
            "status": {"enum": STATUSES},
            "grade": {"bsonType": ["number", "null"], "minimum": 0, "maximum": 100},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        },
    }
}

VALIDATORS = {
    "students": STUDENTS_VALIDATOR,
    "courses": COURSES_VALIDATOR,
    "enrollments": ENROLLMENTS_VALIDATOR,
}

#: The twelve indexes of the design (excluding the automatic ``_id`` index).
INDEXES: Dict[str, List[Dict[str, Any]]] = {
    "students": [
        {"name": "uq_students_student_id", "keys": [("student_id", ASCENDING)], "unique": True},
        {"name": "uq_students_email", "keys": [("email", ASCENDING)], "unique": True},
        {"name": "ix_students_department_year", "keys": [("department", ASCENDING), ("academic_year", ASCENDING)]},
        {"name": "ix_students_gpa_desc", "keys": [("gpa", DESCENDING)]},
        {"name": "ix_students_name", "keys": [("last_name", ASCENDING), ("first_name", ASCENDING)]},
    ],
    "courses": [
        {"name": "uq_courses_course_id", "keys": [("course_id", ASCENDING)], "unique": True},
        {"name": "ix_courses_term_department",
         "keys": [("academic_year", ASCENDING), ("semester", ASCENDING), ("department", ASCENDING)]},
    ],
    "enrollments": [
        {"name": "uq_enrollments_enrollment_id", "keys": [("enrollment_id", ASCENDING)], "unique": True},
        {"name": "uq_enrollments_active_student_course_term",
         "keys": [("student_ref", ASCENDING), ("course_ref", ASCENDING),
                  ("semester", ASCENDING), ("academic_year", ASCENDING)],
         "unique": True, "partialFilterExpression": {"status": "enrolled"}},
        {"name": "ix_enrollments_student_term",
         "keys": [("student_ref", ASCENDING), ("academic_year", ASCENDING), ("semester", ASCENDING)]},
        {"name": "ix_enrollments_course_status", "keys": [("course_ref", ASCENDING), ("status", ASCENDING)]},
        {"name": "ix_enrollments_term_status",
         "keys": [("academic_year", ASCENDING), ("semester", ASCENDING), ("status", ASCENDING)]},
    ],
}


def expected_index_names() -> Dict[str, List[str]]:
    return {c: [i["name"] for i in specs] for c, specs in INDEXES.items()}


def _index_kwargs(spec: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in spec.items() if k not in ("keys",)}


def inspect_database(db: Database) -> Dict[str, Any]:
    """Read-only inspection: existing collections, non-conforming documents, unexpected indexes."""
    existing = set(db.list_collection_names())
    report: Dict[str, Any] = {}
    expected = expected_index_names()
    for name in COLLECTIONS:
        entry: Dict[str, Any] = {"exists": name in existing}
        if name in existing:
            coll = db[name]
            entry["documents"] = coll.estimated_document_count()
            entry["nonconforming_documents"] = coll.count_documents({"$nor": [VALIDATORS[name]]})
            entry["unexpected_indexes"] = [
                i["name"] for i in coll.list_indexes()
                if i["name"] != "_id_" and i["name"] not in expected[name]
            ]
        report[name] = entry
    return report


def ensure_schema(db: Database, *, apply: bool = True, drop_unexpected_indexes: bool = False) -> Dict[str, Any]:
    """Create/update collections, validators and indexes. Idempotent; never deletes data.

    A collection holding documents that violate the documented validator (for example the old
    simplified schema) is **skipped** and reported: it needs a migration or a fresh database.
    """
    state = inspect_database(db)
    result: Dict[str, Any] = {}
    for name in COLLECTIONS:
        info = state[name]
        actions: List[str] = []
        problems: List[str] = []
        if info["exists"] and info.get("nonconforming_documents"):
            problems.append(
                f"{info['nonconforming_documents']} document(s) do not match the documented schema "
                "(legacy data?). Collection left untouched; migrate it or use a fresh database."
            )
            result[name] = {"actions": actions, "problems": problems, "skipped": True}
            continue
        if info["exists"] and info.get("unexpected_indexes"):
            if drop_unexpected_indexes:
                for idx in info["unexpected_indexes"]:
                    actions.append(f"drop unexpected index {idx}")
                    if apply:
                        db[name].drop_index(idx)
            else:
                problems.append(
                    "Unexpected index(es): " + ", ".join(info["unexpected_indexes"])
                    + ". Re-run with --drop-legacy-indexes to remove them."
                )
        opts = {"validator": VALIDATORS[name], "validationLevel": "strict", "validationAction": "error"}
        if not info["exists"]:
            actions.append("create collection with validator")
            if apply:
                db.create_collection(name, **opts)
        else:
            actions.append("update validator (collMod)")
            if apply:
                db.command("collMod", name, **opts)
        existing_idx = {i["name"]: i for i in db[name].list_indexes()} if info["exists"] or apply else {}
        for spec in INDEXES[name]:
            if spec["name"] in existing_idx:
                continue
            actions.append(f"create index {spec['name']}")
            if apply:
                try:
                    db[name].create_index(spec["keys"], **_index_kwargs(spec))
                except OperationFailure as exc:
                    problems.append(f"index {spec['name']}: {exc.details.get('errmsg', exc)}")
        result[name] = {"actions": actions, "problems": problems, "skipped": False}
    return result


def verify_schema(db: Database) -> List[str]:
    """Return a list of discrepancies between the live database and the design (empty = OK)."""
    issues: List[str] = []
    try:
        existing = {c["name"]: c for c in db.list_collections()}
        for name in COLLECTIONS:
            if name not in existing:
                issues.append(f"collection {name} is missing")
                continue
            if "validator" not in existing[name].get("options", {}):
                issues.append(f"collection {name} has no validator")
            have = {i["name"] for i in db[name].list_indexes()}
            for idx in expected_index_names()[name]:
                if idx not in have:
                    issues.append(f"index {idx} is missing on {name}")
    except PyMongoError as exc:
        issues.append(f"could not inspect database: {type(exc).__name__}")
    return issues
