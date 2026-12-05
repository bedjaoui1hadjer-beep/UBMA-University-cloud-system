"""Routes for the enrollments resource."""

from __future__ import annotations

from ..services import enrollment_service as svc
from ..utils.responses import created, no_content, ok
from ..utils.routing import Request, route


def list_(req: Request):
    data, meta = svc.list_enrollments(req.db, req.query)
    return ok(data, meta)


def get(req: Request):
    return ok(svc.get_enrollment(req.db, req.params["id"]))


def create(req: Request):
    return created(svc.create_enrollment(req.db, req.body))


def update(req: Request):
    return ok(svc.update_enrollment(req.db, req.params["id"], req.body))


def delete(req: Request):
    svc.delete_enrollment(req.db, req.params["id"])
    return no_content()


ROUTES = [
    route("GET", "/api/enrollments", list_),
    route("POST", "/api/enrollments", create),
    route("GET", "/api/enrollments/{id}", get),
    route("PUT", "/api/enrollments/{id}", update),
    route("PATCH", "/api/enrollments/{id}", update),
    route("DELETE", "/api/enrollments/{id}", delete),
]
