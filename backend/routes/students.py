"""Routes for the students resource."""

from __future__ import annotations

from ..services import student_service as svc
from ..utils.responses import created, no_content, ok
from ..utils.routing import Request, route


def list_(req: Request):
    data, meta = svc.list_students(req.db, req.query)
    return ok(data, meta)


def get(req: Request):
    return ok(svc.get_student(req.db, req.params["id"]))


def create(req: Request):
    return created(svc.create_student(req.db, req.body))


def update(req: Request):
    return ok(svc.update_student(req.db, req.params["id"], req.body))


def delete(req: Request):
    svc.delete_student(req.db, req.params["id"])
    return no_content()


ROUTES = [
    route("GET", "/api/students", list_),
    route("POST", "/api/students", create),
    route("GET", "/api/students/{id}", get),
    route("PUT", "/api/students/{id}", update),
    route("PATCH", "/api/students/{id}", update),
    route("DELETE", "/api/students/{id}", delete),
]
