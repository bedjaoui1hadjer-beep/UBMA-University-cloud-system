# UBMA University Cloud Management System

Master 1 Advanced Databases mini-project, Université Badji Mokhtar – Annaba.
A web interface for managing students, courses and enrollments, backed by a Python API and a
MongoDB Atlas cloud database.

## Architecture

```
Browser (vanilla JS, ES modules)  --HTTP/JSON-->  Python API (http.server)  --PyMongo-->  MongoDB Atlas
http://localhost:5501                              http://127.0.0.1:8000/api               university_db
```

* The browser never connects to MongoDB; credentials exist only in the backend `.env`.
* One shared `MongoClient` (connection pool) serves all requests.
* Integrity is enforced in three layers: database validators, unique/partial indexes, service rules.
  Details: `docs/database_design.md` (authoritative) and `docs/architecture.md`.

## Technology stack

Python 3.12+, standard-library `http.server`, PyMongo, python-dotenv, MongoDB Atlas,
HTML/CSS and vanilla JavaScript (ES6 modules). Tests: pytest.

## Project structure

```
backend/
  config.py  database.py  schema.py  server.py
  routes/       health, students, courses, enrollments, analytics, database
  services/     student, course, enrollment, analytics (+ common)
  validators/   student, course, enrollment (+ common)
  utils/        responses, serializers, exceptions, cors, routing, terms, identifiers
frontend/       index.html, css/, js/
docs/           database_design.md, architecture.md
tests/          unit + integration tests
setup_database.py   insert_data.py   test_mongodb.py
.env.example   requirements.txt   requirements-dev.txt
```

## Setup (Windows PowerShell)

```powershell
cd "path\to\UBMA University cloud system"

# 1. Python environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# if script execution is blocked:  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 2. Dependencies
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

# 3. Configuration
Copy-Item .env.example .env
notepad .env
```

In `.env` set `MONGODB_URI` to your Atlas connection string and `MONGODB_DATABASE=university_db`
(the canonical name; earlier files used `ubma_cloud` / `university_cloud`). In Atlas, add your IP
address under *Network Access* and use a database user limited to `readWrite` on that database.
`.env` is git-ignored; never commit it.

### Initialise the database

```powershell
python setup_database.py --check     # optional: report only, changes nothing
python setup_database.py             # creates collections, validators and the 12 indexes
python insert_data.py                # optional sample data (10 students, 6 courses, 13 enrollments)
```

Both scripts are safe to repeat and never delete data. If the database still holds documents of
the old simplified schema, `setup_database.py` reports them and leaves that collection untouched:
use the fresh `university_db`, or migrate the old data first. Old indexes are removed only with
`--drop-legacy-indexes`. If seat counters ever drift, `--repair-counters` recomputes them.

## Run

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\.venv\Scripts\Activate.ps1
# Terminal 1: API
python -m backend.server          # http://127.0.0.1:8000/api/health

# Terminal 2: frontend (origin allowed by CORS: 5501)
cd frontend
npx serve -l 5501                 # or VS Code Live Server on port 5501
```

Open <http://localhost:5501>. The interface shows "backend unavailable" until the API is up.

## API

Base URL `http://127.0.0.1:8000/api`. Success: `{"data": ..., "meta": ...}`.
Error: `{"success": false, "error": "CODE", "message": "...", "details": {...}}`.
Identifiers in URLs are business keys (`STU-2025-0001`, `CS401`, `ENR-2025-000001`); the 24-hex `_id` is also accepted.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/health/database` | API + MongoDB status (503 if the database is unreachable) |
| GET | `/students` | list; `search`, `department`, `academic_year`, `is_active`, `sort` (`name`,`gpa`,`year`,`id`; `-desc`), `page`, `limit` |
| POST / GET / PUT,PATCH / DELETE | `/students`, `/students/{id}` | create, read, update (partial allowed), delete (restricted if history) |
| GET | `/courses` | list; `search`, `department`, `semester` (`Fall 2025`), `academic_year`, `is_active`, `available=true`, `sort`, `page`, `limit` |
| POST / GET / PUT,PATCH / DELETE | `/courses`, `/courses/{id}` | CRUD; delete with history deactivates and answers 409 |
| GET | `/enrollments` | list with student/course names; `status`, `semester`, `student_id`, `course_id`, `search`, `sort`, `page`, `limit` |
| POST / GET / PUT,PATCH / DELETE | `/enrollments`, `/enrollments/{id}` | create (atomic seat reservation), change `status`/`grade`, delete |
| GET | `/analytics` | dashboard bundle (all charts) |
| GET | `/analytics/students-per-department`, `gpa-by-department`, `course-popularity`, `enrollment-distribution`, `multi-course-students`, `available-courses`, `high-gpa-students`, `department-students`, `students-without-enrollment`, `transcript/{student_id}` | design queries Q1–Q10 |
| GET | `/analytics/audit/seat-counters`, `/analytics/audit/orphans` | integrity audits M1, M2 |
| GET | `/database` | connection state, database name, collections, live indexes |

Status codes: 200, 201, 204, 400 (validation / bad id / bad JSON), 404, 405, 409 (duplicate, full or
closed course, invalid transition, restricted delete), 413, 422 (missing reference, inactive student,
capacity below enrollment), 503 (database unavailable), 500.

## Tests

Unit tests (configuration, validators, serializers) need nothing. Integration tests (CRUD, duplicates,
capacity, concurrency, analytics, CORS, schema) need a MongoDB server. **Use a local or throw-away
server, never the Atlas production cluster**: each run creates a database named `ubma_test_<random>`
and drops it afterwards, and the tests refuse to run if `TEST_MONGODB_URI` equals `MONGODB_URI`.

```powershell
# unit tests only
python -m pytest

# full suite against a local MongoDB (e.g. Docker: docker run -d -p 27017:27017 mongo:7)
$env:TEST_MONGODB_URI = "mongodb://127.0.0.1:27017/?directConnection=true"
python -m pytest

# or a separate free Atlas cluster / project dedicated to testing
$env:TEST_MONGODB_URI = "mongodb+srv://user:pass@test-cluster.mongodb.net/"
python -m pytest
```

Without `TEST_MONGODB_URI` the integration tests are reported as skipped, not passed.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Configuration error: Missing required environment variable: MONGODB_URI` | `.env` missing or not in the project root |
| `ServerSelectionTimeoutError` / API answers 503 | Atlas *Network Access* does not allow your IP, wrong credentials, or no internet |
| Frontend shows "Backend unavailable" | API not running, wrong port, or frontend not served from an origin listed in `CORS_ORIGINS` |
| Browser console: CORS error | serve the frontend on port 5501 or add the origin to `CORS_ORIGINS` |
| `setup_database.py` reports non-conforming documents | collection holds old-schema data; use `MONGODB_DATABASE=university_db` (fresh) or migrate |
| `409 COURSE_FULL` | capacity reached; raise the course capacity or drop an enrollment |
| `409 DELETE_RESTRICTED` | history exists; deactivate instead (the interface offers it) |
| Activate.ps1 blocked | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
