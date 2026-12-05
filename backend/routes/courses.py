"""Routes for the courses resource."""

from __future__ import annotations

from ..services import course_service as svc
from ..utils.responses import created, no_content, ok
from ..utils.routing import Request, route


def list_(req: Request):
    data, meta = svc.list_courses(req.db, req.query)
    return ok(data, meta)


def get(req: Request):
    return ok(svc.get_course(req.db, req.params["id"]))


def create(req: Request):
    return created(svc.create_course(req.db, req.body))


def update(req: Request):
    return ok(svc.update_course(req.db, req.params["id"], req.body))


def delete(req: Request):
    svc.delete_course(req.db, req.params["id"])
    return no_content()


ROUTES = [
    route("GET", "/api/courses", list_),
    route("POST", "/api/courses", create),
    route("GET", "/api/courses/{id}", get),
    route("PUT", "/api/courses/{id}", update),
    route("PATCH", "/api/courses/{id}", update),
    route("DELETE", "/api/courses/{id}", delete),
]
