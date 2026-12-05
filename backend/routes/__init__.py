"""Routes package: HTTP route handlers grouped by resource."""

from __future__ import annotations

from typing import List

from ..utils.routing import Route


def build_routes() -> List[Route]:
    from . import analytics, courses, database, enrollments, health, students

    routes: List[Route] = []
    for module in (health, students, courses, enrollments, analytics, database):
        routes.extend(module.ROUTES)
    return routes
