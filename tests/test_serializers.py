"""Serialisation of BSON values (no database needed)."""

import json
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from bson import Decimal128, Int64, ObjectId

from backend.utils.responses import encode
from backend.utils.serializers import serialize


def test_objectid_and_underscore_id():
    oid = ObjectId()
    assert serialize({"_id": oid, "ref": oid}) == {"id": str(oid), "ref": str(oid)}


def test_datetime_iso_utc_and_date_only_fields():
    dt = datetime(2025, 9, 2, 10, 15, tzinfo=timezone.utc)
    out = serialize({"created_at": dt, "enrollment_date": dt}, date_only=["enrollment_date"])
    assert out == {"created_at": "2025-09-02T10:15:00Z", "enrollment_date": "2025-09-02"}


def test_non_utc_datetime_is_converted_to_utc():
    dt = datetime(2025, 9, 2, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    assert serialize(dt) == "2025-09-02T10:00:00Z"


def test_decimal128_decimal_int64_and_nan():
    assert serialize(Decimal128("3.62")) == 3.62
    assert serialize(Decimal("1.5")) == 1.5
    assert serialize(Int64(7)) == 7 and isinstance(serialize(Int64(7)), int)
    assert serialize(float("nan")) is None and serialize(math.inf) is None


def test_nested_structures_roundtrip_through_json():
    doc = {"_id": ObjectId(), "items": [{"x": Decimal128("2")}, ObjectId()], "n": None, "ok": True}
    json.loads(encode(serialize(doc)))
