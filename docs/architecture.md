# Architecture

Purpose: describes the overall architecture of the University Cloud Management System.

```
Browser (HTML/CSS/ES6 modules, http://localhost:5501)
   |  fetch, JSON over HTTP, CORS-restricted
   v
Python API (http.server, ThreadingHTTPServer, http://127.0.0.1:8000/api)
   |  routes -> validators -> services
   v
PyMongo (one shared MongoClient, connection pool, TLS)
   v
MongoDB Atlas (database university_db: students, courses, enrollments)
```

Only the Python process knows the connection string; the browser never talks to MongoDB.

## Backend layers

| Layer | Files | Responsibility |
|---|---|---|
| Configuration | `backend/config.py` | Reads `.env` / environment once, validates it, never prints secrets |
| Connection | `backend/database.py` | One pooled `MongoClient`, `ping`, collection/index report |
| Schema | `backend/schema.py` | `$jsonSchema` validators and the 12 indexes of the design (used by `setup_database.py` only) |
| HTTP | `backend/server.py`, `backend/utils/` | Parsing, routing, CORS, size limit, error translation, JSON serialisation |
| Routes | `backend/routes/` | One module per resource; thin: parse request, call a service, build the response |
| Validators | `backend/validators/` | Payload validation with per-field messages (HTTP 400) |
| Services | `backend/services/` | Business rules and all database access |

Importing a module never connects, creates collections or inserts data. Initialisation is explicit:
`python setup_database.py`.

## Integrity enforcement (three layers, design section 7.1)

1. Database validators (`$jsonSchema` + `$expr` capacity invariant).
2. Unique and partial unique indexes (business keys, one active enrollment per student/course/term).
3. Services: reference existence, atomic seat reservation, status transitions, restrict-then-deactivate deletion.

## Request path

`ApiHandler` -> route match -> body parse (size limited) -> route handler -> service -> PyMongo ->
`ApiResponse` -> JSON (`{"data": ..., "meta": ...}` or `{"success": false, "error": CODE, "message": ...}`).
Driver exceptions are translated to safe errors (`503` unreachable database, `409` duplicate key,
`500` otherwise) without stack traces or credentials in the response.
