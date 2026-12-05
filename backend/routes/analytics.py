"""Routes for analytics endpoints."""

from __future__ import annotations

from ..schema import DEPARTMENTS
from ..services import analytics_service as svc
from ..utils.exceptions import ValidationError
from ..utils.responses import ok
from ..utils.routing import Request, route


def dashboard(req: Request):
    return ok(svc.dashboard(req.db))


def students_per_department(req: Request):
    return ok(svc.students_per_department(req.db, req.query.get("active_only") == "true"))


def gpa_by_department(req: Request):
    return ok(svc.average_gpa_per_department(req.db, req.query.get("active_only") == "true"))


def course_popularity(req: Request):
    limit = req.query.get("limit", "10")
    if not limit.isdigit() or not 1 <= int(limit) <= 100:
        raise ValidationError("limit must be between 1 and 100.")
    return ok(svc.course_popularity(req.db, req.query.get("academic_year"), int(limit)))


def enrollment_distribution(req: Request):
    return ok(svc.enrollment_distribution(req.db))


def multi_course(req: Request):
    t = svc.parse_term_query(req.query)
    return ok(svc.multi_course_students(req.db, t["semester"], t["academic_year"]))


def available_courses(req: Request):
    t = svc.parse_term_query(req.query)
    return ok(svc.available_courses(req.db, t["semester"], t["academic_year"]))


def high_gpa(req: Request):
    raw = req.query.get("min", "3.5")
    try:
        threshold = float(raw)
    except ValueError:
        raise ValidationError("min must be a number between 0 and 4.") from None
    if not 0 <= threshold <= 4:
        raise ValidationError("min must be a number between 0 and 4.")
    return ok(svc.students_above_gpa(req.db, threshold))


def department_students(req: Request):
    dept = req.query.get("department", "")
    if dept not in DEPARTMENTS:
        raise ValidationError("department must be one of: " + ", ".join(DEPARTMENTS))
    return ok(svc.students_of_department(req.db, dept))


def without_enrollment(req: Request):
    return ok(svc.students_without_enrollment(req.db))


def transcript(req: Request):
    return ok(svc.student_transcript(req.db, req.params["id"]))


def reconciliation(req: Request):
    return ok(svc.counter_reconciliation(req.db))


def orphans(req: Request):
    return ok(svc.orphan_enrollments(req.db))


ROUTES = [
    route("GET", "/api/analytics", dashboard),
    route("GET", "/api/analytics/students-per-department", students_per_department),
    route("GET", "/api/analytics/gpa-by-department", gpa_by_department),
    route("GET", "/api/analytics/course-popularity", course_popularity),
    route("GET", "/api/analytics/enrollment-distribution", enrollment_distribution),
    route("GET", "/api/analytics/multi-course-students", multi_course),
    route("GET", "/api/analytics/available-courses", available_courses),
    route("GET", "/api/analytics/high-gpa-students", high_gpa),
    route("GET", "/api/analytics/department-students", department_students),
    route("GET", "/api/analytics/students-without-enrollment", without_enrollment),
    route("GET", "/api/analytics/transcript/{id}", transcript),
    route("GET", "/api/analytics/audit/seat-counters", reconciliation),
    route("GET", "/api/analytics/audit/orphans", orphans),
]
