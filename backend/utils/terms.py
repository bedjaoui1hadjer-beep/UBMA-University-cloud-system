"""Academic-term helpers (semester + academic year <-> display label)."""

from __future__ import annotations

import re
from typing import Optional, Tuple

SEMESTERS = ("Fall", "Spring", "Summer")
_YEAR_RE = re.compile(r"^(\d{4})-(\d{4})$")
_LABEL_RE = re.compile(r"^\s*(fall|spring|summer)\s+(\d{4})\s*$", re.IGNORECASE)


def is_valid_academic_year(value: str) -> bool:
    m = _YEAR_RE.match(value or "")
    return bool(m) and int(m.group(2)) == int(m.group(1)) + 1


def term_label(semester: str, academic_year: str) -> str:
    """``Fall`` + ``2025-2026`` -> ``Fall 2025``; Spring/Summer use the second year."""
    m = _YEAR_RE.match(academic_year or "")
    if not m:
        return semester
    return f"{semester} {m.group(1) if semester == 'Fall' else m.group(2)}"


def parse_term_label(text: str) -> Optional[Tuple[str, str]]:
    """``Fall 2025`` -> (``Fall``, ``2025-2026``); ``Spring 2026`` -> (``Spring``, ``2025-2026``)."""
    m = _LABEL_RE.match(text or "")
    if not m:
        return None
    semester = m.group(1).capitalize()
    year = int(m.group(2))
    start = year if semester == "Fall" else year - 1
    return semester, f"{start}-{start + 1}"
