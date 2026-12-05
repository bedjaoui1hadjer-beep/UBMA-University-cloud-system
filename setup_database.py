"""Explicit database initialisation for the UBMA University Cloud System.

Creates (or updates) the three collections with their ``$jsonSchema`` validators and the twelve
indexes documented in docs/database_design.md. Safe to run repeatedly; it never deletes
documents or collections.

    python setup_database.py                  # apply
    python setup_database.py --check          # report only, change nothing
    python setup_database.py --drop-legacy-indexes
    python setup_database.py --repair-counters   # recompute courses.enrolled_count
"""

from __future__ import annotations

import argparse
import sys

from pymongo.errors import PyMongoError

from backend import database
from backend.config import ConfigError, get_settings
from backend.schema import COLLECTIONS, ensure_schema, inspect_database, verify_schema
from backend.services.course_service import repair_enrolled_counts


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="inspect and report only")
    parser.add_argument("--drop-legacy-indexes", action="store_true",
                        help="drop indexes that are not part of the documented design")
    parser.add_argument("--repair-counters", action="store_true",
                        help="recompute courses.enrolled_count from the enrollments")
    args = parser.parse_args(argv)

    try:
        settings = get_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    db = database.get_db(settings)
    try:
        info = database.ping(db)
        print(f"Connected. Database: {settings.database_name}  (server {info['server_version']}, {info['latency_ms']} ms)")

        print("\nCurrent state:")
        for name, st in inspect_database(db).items():
            if not st["exists"]:
                print(f"  {name:<12} missing")
            else:
                print(f"  {name:<12} {st['documents']} document(s), "
                      f"{st['nonconforming_documents']} non-conforming, unexpected indexes: {st['unexpected_indexes'] or 'none'}")

        result = ensure_schema(db, apply=not args.check, drop_unexpected_indexes=args.drop_legacy_indexes)
        print("\n" + ("Planned actions (--check):" if args.check else "Applied actions:"))
        blocked = False
        for name in COLLECTIONS:
            r = result[name]
            for a in r["actions"]:
                print(f"  {name}: {a}")
            for p in r["problems"]:
                print(f"  {name}: WARNING {p}")
                blocked = True
            if r["skipped"]:
                print(f"  {name}: SKIPPED")

        if args.repair_counters and not args.check:
            print(f"\nCounters repaired for {repair_enrolled_counts(db)} course(s).")

        if not args.check:
            issues = verify_schema(db)
            print("\nVerification:", "OK - 3 collections, validators and 12 indexes present." if not issues else "")
            for i in issues:
                print("  -", i)
            blocked = blocked or bool(issues)
        return 1 if blocked else 0
    except PyMongoError as exc:
        print(f"Database error: {type(exc).__name__}. Check MONGODB_URI, network access and credentials.", file=sys.stderr)
        return 3
    finally:
        database.close_client()


if __name__ == "__main__":
    sys.exit(main())
