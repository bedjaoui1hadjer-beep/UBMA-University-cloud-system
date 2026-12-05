"""Centralised conversion of BSON/Python values into JSON-safe values."""

from __future__ import annotations

import base64
import math
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterable

from bson import Decimal128, Int64, ObjectId


def iso_datetime(value: datetime) -> str:
    """UTC ISO-8601 with a trailing ``Z`` (naive datetimes are treated as UTC)."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def serialize(value: Any, *, date_only: Iterable[str] = (), _key: str = "") -> Any:
    """Recursively convert ``value`` to something ``json.dumps`` accepts.

    * ``ObjectId`` -> hex string; a top-level ``_id`` key becomes ``id``.
    * ``datetime`` -> ISO string; keys listed in ``date_only`` become ``YYYY-MM-DD``.
    * ``Decimal128`` / ``Decimal`` -> float; ``Int64`` -> int; NaN/Infinity -> None.
    """
    date_only = tuple(date_only)
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            out_key = "id" if key == "_id" else key
            out[out_key] = serialize(item, date_only=date_only, _key=key)
        return out
    if isinstance(value, (list, tuple, set)):
        return [serialize(v, date_only=date_only, _key=_key) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if _key in date_only:
            return value.astimezone(timezone.utc).date().isoformat() if value.tzinfo else value.date().isoformat()
        return iso_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal128):
        return serialize(value.to_decimal())
    if isinstance(value, Decimal):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, Int64):
        return int(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(bytes(value)).decode("ascii")
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)
