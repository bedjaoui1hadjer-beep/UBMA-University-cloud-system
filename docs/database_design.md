# Database Design — University Cloud Management System

| | |
|---|---|
| **Project** | Cloud-Based University Management System (Master 1 — Advanced Databases mini-project) |
| **Phase** | 2 — Database analysis and design |
| **Database** | MongoDB Atlas (design targets MongoDB 6.0 or later; Atlas clusters currently run newer releases) |
| **Access path** | Vanilla frontend → Python `http.server` API → PyMongo → MongoDB Atlas |
| **Status** | Design proposal, pending review. Nothing in this document has been executed against a database. |

## Contents

1. [Introduction](#1-introduction)
2. [Data Requirements](#2-data-requirements)
3. [Collection Design](#3-collection-design)
4. [Document Examples](#4-document-examples)
5. [Relationship Analysis](#5-relationship-analysis)
6. [Indexing Strategy](#6-indexing-strategy)
7. [Validation and Integrity Rules](#7-validation-and-integrity-rules)
8. [Query Design](#8-query-design)
9. [Cloud Architecture](#9-cloud-architecture)
10. [Technical Justifications](#10-technical-justifications)
- [Appendix A — Phase 3 Implementation Plan](#appendix-a--phase-3-implementation-plan)

---

## 1. Introduction

### 1.1 Context and objectives

The University Cloud Management System manages three kinds of academic information: **students**, **courses**, and the **enrollments** that link them. On top of these records it must provide academic statistics (department counts, average grade point average, course popularity, enrollment distribution) and database-operations views (connection status, collection sizes, indexes, query timings).

The persistence layer is MongoDB Atlas, a managed cloud document database. The application never talks to the database from the browser: all access goes through a Python HTTP API that uses the PyMongo driver. This document specifies the logical and physical database design that this API will rely on. It covers the data model, relationships, indexes, validation, the queries required by the application, and the cloud architecture.

### 1.2 Scope of this document

This phase is limited to analysis and design. No connection to Atlas is made, no collection is created, and no application code is written. All code fragments in this document (validators, index definitions, queries, pipelines) are **specifications** to be implemented and tested in later phases. Wherever a result is shown, it is labelled *illustrative*: it shows the shape of the output, not the outcome of an execution.

### 1.3 Design principles

1. **Workload-driven modelling.** In MongoDB, schema design follows the access patterns. The model below is derived from the queries listed in Section 8, not from a purely entity-relationship view.
2. **Reference by default, embed only with a reason.** The data is relational in nature (a many-to-many relationship with attributes), so the model uses references and controlled denormalization rather than large embedded arrays.
3. **Defence in depth for integrity.** Integrity is enforced at three levels: document validation in the database, unique indexes, and business rules in the application. MongoDB has no foreign keys, so the third level carries the referential integrity.
4. **Simplicity appropriate to the scale.** The target is a mini-project with thousands of documents, not billions. The design avoids sharding, bucketing, and other patterns that would add complexity without measurable benefit, but it remains compatible with them.

### 1.4 Assumptions

| # | Assumption | Impact if changed |
|---|---|---|
| A1 | GPA uses a 0.0–4.0 scale. | Change one constant in the validator (`maximum`). |
| A2 | `academic_year` on a *student* is the year of study (1–5: three Licence years plus two Master years). On a *course* or *enrollment* it is the calendar academic year, written `2025-2026`. | None on structure; the two meanings are documented in Section 3.3. |
| A3 | A course document represents one **offering** (a course given in one semester of one academic year). | If courses were reusable across terms, an `offerings` collection would be needed. |
| A4 | Semesters are `Fall`, `Spring`, `Summer`. | Edit the enum with `collMod`. |
| A5 | The Atlas cluster is a replica set (always true on Atlas, including the free tier), so multi-document transactions are available. Support on the chosen tier is to be confirmed in Phase 3. | The capacity design in Section 7.4 works without transactions. |

---

## 2. Data Requirements

### 2.1 Information to be stored

From the functional description, the system must persist:

- **Persons enrolled at the university:** identity, contact e-mail, demographic data, department, year of study, GPA, and administrative dates.
- **Courses offered:** name, description, department, credit value, instructor, capacity, and the term in which they are given.
- **The participation of a student in a course:** the date, the term, the status of the participation (for example *enrolled* or *dropped*), and the grade obtained.

The following are **not** stored, because they are derived from the data above and can be recomputed by aggregation at any time: total counts, average GPA, department statistics, popularity rankings, and enrollment distributions. Storing them would create redundant data that can fall out of sync (see Section 3.5).

### 2.2 Entity: Student

**Purpose.** Represents a person enrolled at the university. It is the subject of enrollments and the source of the department and GPA statistics.

| Attribute | BSON type | Required | Validation rule | Notes |
|---|---|---|---|---|
| `_id` | ObjectId | auto | system generated | Technical primary key |
| `student_id` | String | Yes | `STU-YYYY-NNNN`, unique | Human-readable business key |
| `first_name` | String | Yes | 1–50 characters | |
| `last_name` | String | Yes | 1–50 characters | |
| `email` | String | Yes | lowercase, e-mail pattern, unique | Lowercase is enforced by the pattern |
| `date_of_birth` | Date | Yes | valid date, stored at 00:00 UTC | Plausible age checked by the application |
| `gender` | String | No | `male`, `female`, `other` | Optional personal data |
| `department` | String | Yes | one of the department list | See below |
| `academic_year` | Int32 | Yes | 1 to 5 | Year of study |
| `gpa` | Number | No | 0.0 to 4.0 | Absent until the first graded term |
| `enrollment_date` | Date | Yes | valid date | Date of admission to the university |
| `is_active` | Boolean | Yes | true/false | Soft-deactivation flag (Section 7.6) |
| `created_at` | Date | Yes | set once by the application | |
| `updated_at` | Date | Yes | set on every update | |

*Department list:* Computer Science, Mathematics, Physics, Electrical Engineering, Chemistry, Biology.

**Identifiers.** `_id` (technical) and `student_id` (business, unique).
**Relationships.** One student has zero or more enrollments (one-to-many).

### 2.3 Entity: Course

**Purpose.** Represents one course offering in a given term, with its capacity. It is the object of enrollments and the source of the popularity and capacity statistics.

| Attribute | BSON type | Required | Validation rule | Notes |
|---|---|---|---|---|
| `_id` | ObjectId | auto | system generated | Technical primary key |
| `course_id` | String | Yes | `^[A-Z]{2,4}[0-9]{3}$`, unique | e.g. `CS401` |
| `course_name` | String | Yes | 1–120 characters | |
| `description` | String | No | up to 1000 characters | |
| `department` | String | Yes | one of the department list | |
| `credits` | Int32 | Yes | 1 to 12 | |
| `instructor` | String | Yes | 1–100 characters | Kept as a string (no instructors collection in scope) |
| `maximum_capacity` | Int32 | Yes | 1 to 1000 | Seats available in total |
| `enrolled_count` | Int32 | Yes | 0 ≤ value ≤ `maximum_capacity` | **Added.** Seats currently taken (Section 3.4) |
| `semester` | String | Yes | `Fall`, `Spring`, `Summer` | |
| `academic_year` | String | Yes | `YYYY-YYYY` | **Added.** Completes the identity of the offering |
| `is_active` | Boolean | Yes | true/false | **Added.** Open for new enrollments |
| `created_at` | Date | Yes | | |
| `updated_at` | Date | Yes | | |

**Identifiers.** `_id` (technical) and `course_id` (business, unique).
**Relationships.** One course has zero or more enrollments (one-to-many).

### 2.4 Entity: Enrollment

**Purpose.** Records that a student takes a course in a term. It is the *associative entity* that resolves the many-to-many relationship between students and courses and carries the attributes of that relationship (status and grade).

| Attribute | BSON type | Required | Validation rule | Notes |
|---|---|---|---|---|
| `_id` | ObjectId | auto | system generated | Technical primary key |
| `enrollment_id` | String | Yes | `ENR-YYYY-NNNNNN`, unique | Human-readable business key |
| `student_ref` | ObjectId | Yes | must reference `students._id` | Reference (see Section 3.3 for the name) |
| `course_ref` | ObjectId | Yes | must reference `courses._id` | Reference |
| `enrollment_date` | Date | Yes | valid date | |
| `semester` | String | Yes | `Fall`, `Spring`, `Summer` | Copied from the course at enrollment time |
| `academic_year` | String | Yes | `YYYY-YYYY` | Copied from the course at enrollment time |
| `status` | String | Yes | `enrolled`, `completed`, `dropped`, `failed` | |
| `grade` | Number or null | No | 0 to 100 | Null/absent until the course is completed |
| `created_at` | Date | Yes | | |
| `updated_at` | Date | Yes | | |

**Identifiers.** `_id` (technical), `enrollment_id` (business, unique), and the composite *natural* key (`student_ref`, `course_ref`, `semester`, `academic_year`) among active enrollments (Section 6.3).
**Relationships.** Each enrollment belongs to exactly one student and exactly one course (many-to-one in both directions).

**Status semantics.**

| Status | Meaning | Occupies a seat |
|---|---|---|
| `enrolled` | The student currently follows the course | Yes |
| `completed` | The course was passed; `grade` is set | No |
| `failed` | The course was followed but not passed | No |
| `dropped` | The student left before the end | No |

---

## 3. Collection Design

### 3.1 Physical model

The database `university_db` contains three collections: `students`, `courses`, and `enrollments`. Each entity of Section 2 maps to exactly one collection, and the relationships between them are expressed through **references** (an `ObjectId` stored in the enrollment pointing at the `_id` of the student or the course). No collection embeds another.

### 3.2 Identifier strategy (decision D1)

Every document has two kinds of identifier:

| Identifier | Type | Role |
|---|---|---|
| `_id` | ObjectId | Technical primary key, generated by MongoDB, immutable, always indexed. **Used for references.** |
| `student_id`, `course_id`, `enrollment_id` | String | Business key shown to users, searched by users, protected by a unique index. |

**Decision.** Enrollments reference the `_id` of the parent documents, not the business keys.

**Alternatives considered.**

- *Reference the business key.* It makes enrollment documents human-readable, but a business key is data that users may need to correct (a typing error in `student_id`). Changing it would require updating every related enrollment, which is exactly the kind of cascading update the design wants to avoid.
- *Use the business key as `_id`.* This removes one index but makes the key immutable (MongoDB forbids changing `_id`) and couples storage identity to a presentation concern.

**Consequence.** Business keys can be corrected freely; references never break. Human-readable output is obtained with `$lookup` (Section 8) at read time.

### 3.3 Field naming and mapping to the specification

All fields use `snake_case`. Three names deviate from the original attribute list for technical reasons; they are listed here so that the mapping stays explicit.

| Specification | Implemented | Reason |
|---|---|---|
| `GPA` | `gpa` | Consistency with the `snake_case` convention used by every other field. |
| `enrollments.student_id` | `student_ref` | In `students`, `student_id` is a **String business key**. Reusing the same name for an **ObjectId reference** in `enrollments` would give one field name two types and invite bugs in queries and joins. |
| `enrollments.course_id` | `course_ref` | Same reason, for `course_id`. |

A second ambiguity concerns `academic_year`. On a **student** it is the *year of study* (integer 1–5). On a **course** and an **enrollment** it is the *calendar academic year* (string such as `2025-2026`). The data types differ, so the two can never be confused in a validator, and the semantics are repeated in the field notes of Section 2.

### 3.4 Attributes added to the specification (all technically justified)

| Added field | Collection | Justification |
|---|---|---|
| `is_active` | students, courses | Supports the deletion policy of Section 7.6: an entity with history is deactivated instead of deleted, which preserves academic records. For courses it also closes registration. |
| `enrolled_count` | courses | A *computed-pattern* counter of seats currently taken. It lets the capacity check run as a **single atomic update** on one document (Section 7.4) and makes "courses with available seats" a query on one collection. Without it, every capacity check would require counting enrollments and would be vulnerable to race conditions. |
| `academic_year` | courses | `semester` alone does not identify a term: `Fall` of 2025 and `Fall` of 2026 are different offerings. Together with `semester`, it completes the identity of the offering (assumption A3). |
| `student_ref`, `course_ref` | enrollments | Replace `student_id`/`course_id` (Section 3.3). |

The enrollment's own `semester` and `academic_year` are **copied from the course at enrollment time** and are never taken from the client. This is deliberate duplication: it freezes the term in the enrollment record, makes term-based statistics possible without a join, and lets the duplicate-prevention index (Section 6.3) work on a single collection.

### 3.5 Derived data and the controlled exceptions

The design stores facts, not statistics. Department counts, average GPA, rankings, and distributions are computed by aggregation pipelines (Section 8), so they are always consistent with the data.

Two stored values are *not* pure facts and are documented as exceptions:

- `students.gpa` is stored as entered. In this project it is an input attribute; computing it from grades would require a grade-to-points mapping that is outside the scope of the requirements.
- `courses.enrolled_count` is a **maintained counter** (denormalization). Its invariant is: *`enrolled_count` equals the number of enrollments of that course with status `enrolled`.* The application maintains it atomically, the database validator bounds it (Section 7.2), and an audit pipeline detects any drift (Section 8, query M1).

### 3.6 Schema design patterns applied

| Pattern | Where | Purpose |
|---|---|---|
| Referencing (associative collection) | `enrollments` | Resolves the many-to-many relationship without unbounded arrays. |
| Computed pattern | `courses.enrolled_count` | Avoids counting on every capacity check. |
| Controlled denormalization | `enrollments.semester`, `enrollments.academic_year` | Term-based queries and duplicate prevention without a join. |
| Soft delete | `is_active` | Preserves history. |

---

## 4. Document Examples

The examples use mongosh notation (`ObjectId`, `ISODate`, `NumberInt`). They are consistent with each other: the enrollment references the student and course shown, and the course counter equals the number of `enrolled` enrollments (one). Dates are stored in UTC.

### 4.1 `students`

```javascript
// example:students
{
  _id: ObjectId("665f1a2b3c4d5e6f7a8b9c01"),
  student_id: "STU-2025-0001",
  first_name: "Amina",
  last_name: "Benali",
  email: "amina.benali@university.example",
  date_of_birth: ISODate("2002-04-17T00:00:00Z"),
  gender: "female",
  department: "Computer Science",
  academic_year: NumberInt(4),
  gpa: 3.62,
  enrollment_date: ISODate("2021-09-15T00:00:00Z"),
  is_active: true,
  created_at: ISODate("2025-09-01T08:30:00Z"),
  updated_at: ISODate("2025-09-01T08:30:00Z")
}
```

### 4.2 `courses`

```javascript
// example:courses
{
  _id: ObjectId("665f1a2b3c4d5e6f7a8b9c02"),
  course_id: "CS401",
  course_name: "Advanced Databases",
  description: "Document stores, indexing, aggregation pipelines and cloud deployment.",
  department: "Computer Science",
  credits: NumberInt(6),
  instructor: "Dr. Karim Haddad",
  maximum_capacity: NumberInt(40),
  enrolled_count: NumberInt(1),
  semester: "Fall",
  academic_year: "2025-2026",
  is_active: true,
  created_at: ISODate("2025-07-10T09:00:00Z"),
  updated_at: ISODate("2025-09-02T10:15:00Z")
}
```

### 4.3 `enrollments`

```javascript
// example:enrollments
{
  _id: ObjectId("665f1a2b3c4d5e6f7a8b9c03"),
  enrollment_id: "ENR-2025-000001",
  student_ref: ObjectId("665f1a2b3c4d5e6f7a8b9c01"),
  course_ref: ObjectId("665f1a2b3c4d5e6f7a8b9c02"),
  enrollment_date: ISODate("2025-09-02T10:15:00Z"),
  semester: "Fall",
  academic_year: "2025-2026",
  status: "enrolled",
  grade: null,
  created_at: ISODate("2025-09-02T10:15:00Z"),
  updated_at: ISODate("2025-09-02T10:15:00Z")
}
```

`grade` is `null` while the course is in progress; when the status becomes `completed` or `failed`, the application sets a number between 0 and 100.

---

## 5. Relationship Analysis

### 5.1 Cardinalities

| Relationship | Cardinality | Implementation |
|---|---|---|
| Student – Enrollment | one-to-many (1 : 0..N) | `enrollments.student_ref` → `students._id` |
| Course – Enrollment | one-to-many (1 : 0..N) | `enrollments.course_ref` → `courses._id` |
| Student – Course | many-to-many (M : N) | Resolved through `enrollments`, which also carries `status` and `grade` |

A student may follow several courses, and a course is followed by several students. Because the relationship has attributes of its own (status, grade, date), it cannot be expressed as a bare list of identifiers; it needs its own entity. The many-to-many relationship therefore decomposes into **two one-to-many relationships** that meet in `enrollments`:

- one student → many enrollments;
- one course → many enrollments;
- each enrollment → exactly one student and exactly one course.

```mermaid
erDiagram
    STUDENTS ||--o{ ENROLLMENTS : "has"
    COURSES  ||--o{ ENROLLMENTS : "receives"

    STUDENTS {
        ObjectId _id PK
        string student_id UK
        string email UK
        string department
        int academic_year
        number gpa
        bool is_active
    }
    COURSES {
        ObjectId _id PK
        string course_id UK
        string department
        string semester
        string academic_year
        int maximum_capacity
        int enrolled_count
        bool is_active
    }
    ENROLLMENTS {
        ObjectId _id PK
        string enrollment_id UK
        ObjectId student_ref FK
        ObjectId course_ref FK
        string semester
        string academic_year
        string status
        number grade
    }
```

### 5.2 References versus embedded documents

Four candidate models were evaluated.

| Model | Description |
|---|---|
| **A** | Embed an `enrollments` array inside each student |
| **B** | Embed an `enrollments` array inside each course |
| **C** | Embed copies of student or course data inside each enrollment |
| **D** *(chosen)* | Separate `enrollments` collection holding references |

| Criterion | A: array in student | B: array in course | C: embedded copies | **D: references** |
|---|---|---|---|---|
| **Data duplication** | Course data is not duplicated, but each course–student fact lives in one student only | Same, mirrored | High: names, departments, and so on repeated in every enrollment | **None** beyond two deliberate term fields |
| **Data consistency** | A course-side change is invisible to the enrollment list; per-course counts need a scan of all students | Same problem for the student side | Stale copies after a student or course update | **Single source of truth** for every fact |
| **Query requirements** | Student view is fast; "popular courses", "capacity", "roster" require unwinding arrays over every student | Course view is fast; "student transcript" and "students in several courses" require a scan of all courses | Reads are fast, but statistics still have to be assembled from copies | **Every query of Section 8 is answered without unwinding arrays** or loading unrelated documents; the join queries use index-supported lookups |
| **Update operations** | A status change rewrites an element inside a large array | Same | A student rename must update every enrollment | **One small document per change**; parents are untouched |
| **Scalability** | Array growth is bounded by courses per student (small), but popular analytics degrade linearly with students | The array is unbounded by class size and approaches the 16 MB document limit for very large courses | Document size is fixed but update fan-out grows | **Documents stay small and constant-sized**; index-supported access scales with the collection |

**Decision.** Model D. The deciding factors are the update and query requirements. Enrollment status changes frequently during a term (enrol, drop, complete), and the application must query the same data from both directions (a student's transcript, a course's roster, course popularity, students in several courses). An embedded array favours one direction and penalises the other, whereas a separate collection with indexed references serves both.

**Cost of the decision.** Reading a student together with course details requires a `$lookup` (a server-side join) or two queries. This is acceptable: the join is index-supported, and the lookup targets are single documents found by `_id`.

### 5.3 Where embedding *is* appropriate

Embedding is still the right choice for data that is read together with its parent, is bounded in size, and has no life of its own. In this design no such sub-structure exists yet. If a student's postal address or a course's weekly timetable were added later, they would be embedded as sub-documents or small arrays in their parent collection.

---

## 6. Indexing Strategy

### 6.1 Principles

- Every index is justified by at least one query in Section 8 or by an integrity rule.
- Compound indexes follow the **equality–sort–range** ordering: equality fields first, then sort fields, then range fields.
- A compound index serves queries on any of its **prefixes**, so redundant single-field indexes are avoided.
- The automatic index on `_id` already supports every `$lookup` that joins on `_id`.

### 6.2 Index catalogue

#### `students`

```javascript
db.students.createIndex({ student_id: 1 }, { unique: true, name: "uq_students_student_id" })
db.students.createIndex({ email: 1 },      { unique: true, name: "uq_students_email" })
db.students.createIndex({ department: 1, academic_year: 1 }, { name: "ix_students_department_year" })
db.students.createIndex({ gpa: -1 },       { name: "ix_students_gpa_desc" })
db.students.createIndex({ last_name: 1, first_name: 1 }, { name: "ix_students_name" })
```

| Index | What it does | Why it is needed | Queries that benefit |
|---|---|---|---|
| `uq_students_student_id` | Rejects a second student with the same business key; direct lookup by `student_id` | Business-key uniqueness cannot be guaranteed by application code alone under concurrency | Student detail (Q9), duplicate prevention |
| `uq_students_email` | Rejects duplicate e-mail addresses | Uniqueness of a contact identifier; the validator forces lowercase, so uniqueness is effectively case-insensitive | Duplicate prevention, login-style lookups |
| `ix_students_department_year` | Groups students by department, then year of study | The most common filter in the student list and the department statistics | Q1, department/year filtering |
| `ix_students_gpa_desc` | Orders students by GPA, highest first | Threshold and top-N queries read the index range instead of scanning | Q2 |
| `ix_students_name` | Orders and searches by name | Alphabetical lists and anchored prefix search (`^Ben`) | Student search and sorting |

#### `courses`

```javascript
db.courses.createIndex({ course_id: 1 }, { unique: true, name: "uq_courses_course_id" })
db.courses.createIndex({ academic_year: 1, semester: 1, department: 1 }, { name: "ix_courses_term_department" })
```

| Index | What it does | Why it is needed | Queries that benefit |
|---|---|---|---|
| `uq_courses_course_id` | Business-key uniqueness and lookup | Same reasoning as for students | Course detail, duplicate prevention |
| `ix_courses_term_department` | Selects the offerings of one term, optionally one department | Courses are always browsed within a term first | Q8, course list filters |

A course list filtered by department alone does not use this index and scans the collection; with a few hundred courses this is cheaper than maintaining a second index.

#### `enrollments`

```javascript
db.enrollments.createIndex({ enrollment_id: 1 }, { unique: true, name: "uq_enrollments_enrollment_id" })

db.enrollments.createIndex(
  { student_ref: 1, course_ref: 1, semester: 1, academic_year: 1 },
  { unique: true,
    partialFilterExpression: { status: "enrolled" },
    name: "uq_enrollments_active_student_course_term" }
)

db.enrollments.createIndex({ student_ref: 1, academic_year: 1, semester: 1 }, { name: "ix_enrollments_student_term" })
db.enrollments.createIndex({ course_ref: 1, status: 1 },                       { name: "ix_enrollments_course_status" })
db.enrollments.createIndex({ academic_year: 1, semester: 1, status: 1 },       { name: "ix_enrollments_term_status" })
```

| Index | What it does | Why it is needed | Queries that benefit |
|---|---|---|---|
| `uq_enrollments_enrollment_id` | Business-key uniqueness | Same as above | Enrollment detail |
| `uq_enrollments_active_student_course_term` | Forbids two **active** enrollments of the same student in the same course and term | Duplicate prevention that survives concurrent requests (Section 6.3) | Write path of every enrollment |
| `ix_enrollments_student_term` | All enrollments of a student, ordered by term, **any status** | Student lookup in enrollments; the partial index above cannot serve it (see 6.3) | Q9, Q10, student detail |
| `ix_enrollments_course_status` | All enrollments of a course, optionally by status | Course lookup in enrollments: rosters, counter reconciliation, deletion checks | M1, course roster, deletion policy |
| `ix_enrollments_term_status` | Selects the enrollments of one term and status | Term-based statistics read only the index fields | Q5, Q6, Q7 |

### 6.3 Preventing duplicate active enrollments

**Requirement.** The same student must not hold two active enrollments in the same course in the same semester and academic year, but history must be preserved: after dropping a course, the student may enrol again, and the dropped record stays in the collection.

**Solution.** A **partial unique index** on the composite (`student_ref`, `course_ref`, `semester`, `academic_year`), restricted to documents whose `status` is `"enrolled"`.

- Uniqueness is checked **only among documents matching the filter**. A `dropped`, `completed`, or `failed` document is outside the index, so it never conflicts with a new `enrolled` one.
- The check is performed by the storage engine and is therefore atomic; two concurrent requests cannot both succeed. The application only has to translate the resulting `DuplicateKeyError` into an HTTP `409 Conflict`.
- Re-activating a dropped enrollment (`dropped` → `enrolled`) re-enters the index and fails with the same error if another active enrollment exists.

**Limitations to keep in mind.**

1. Partial index filters support a restricted set of operators. The design uses only an **equality** on `status`, which is supported on every MongoDB version.
2. A query can use a partial index only when its predicate includes the filter (`status: "enrolled"`). Queries over *all* statuses need a regular index, which is why `ix_enrollments_student_term` exists separately.
3. `semester` and `academic_year` are formally redundant under assumption A3 (a course is one offering). They remain in the key so that the rule stays correct if offerings are ever made reusable, and because the requirement asks for them explicitly.

### 6.4 Read performance versus write overhead

Every index accelerates certain reads and slows every write that touches an indexed field, because the index must be updated within the same operation. It also consumes memory and storage.

| Collection | Indexes (excluding `_id`) | Write cost | Read benefit |
|---|---|---|---|
| `students` | 5 | Low: writes are rare (registrations, edits) | High: lists, filters, rankings |
| `courses` | 2 | Low | High: term browsing |
| `enrollments` | 5 | **Highest**: it is the write-hottest collection (every enrol, drop, grade) | High: all statistics and both directions of the relationship |

The `enrollments` collection carries the most indexes and is also the most frequently written. The trade-off is accepted because (a) the read workload (statistics, rosters, transcripts) dominates writes in an administration system, (b) each indexed document is small, and (c) the number of indexes is kept to the minimum that serves the documented queries. Status updates only touch the indexes that contain `status` (three of the five), and the counter update on `courses` touches no index at all.

### 6.5 Verification plan

Indexes are claims about performance and must be verified, not assumed. In Phase 8 each query of Section 8 will be run with `explain("executionStats")` and the winning plan checked for an `IXSCAN` stage (rather than `COLLSCAN`), together with the ratio of documents examined to documents returned. No such measurement has been performed in this phase.

---

## 7. Validation and Integrity Rules

### 7.1 Three layers of enforcement

| Layer | Mechanism | Guarantees | Cannot guarantee |
|---|---|---|---|
| **1. Document validation** | `$jsonSchema` (plus one `$expr`) validator on each collection | Required fields, BSON types, ranges, enumerations, patterns; capacity invariant | Anything involving *another* document or collection |
| **2. Indexes** | Unique and partial unique indexes | Uniqueness of keys; no duplicate active enrollment, even under concurrency | Existence of referenced documents |
| **3. Application rules** | Python `validators/` and `services/` modules | Reference existence, capacity reservation, deletion policy, status transitions, friendly error messages | Anything if bypassed by direct database access |

The layers are complementary. The application validators give the user a precise error message (`400`) before a request reaches the database. The database validator is the **last line of defence**: it protects the collection against bugs in the application and against anyone connecting to Atlas with another tool. A failure at layer 1 after layer 3 has passed therefore indicates a defect and is logged as such.

**MongoDB validation versus business rules.** Document validation sees only the document being written. It can check that `gpa` lies between 0 and 4, but it cannot check that the student referenced by an enrollment exists, nor that a course still has free seats in the *other* documents. Those rules need a read of other data and are implemented in the application (Sections 7.4 and 7.5).

### 7.2 Validators

The validators below are written as JSON documents ready to be passed to `createCollection` (or `collMod`) in Phase 3 with `validationLevel: "strict"` and `validationAction: "error"`, so that invalid writes are rejected rather than merely logged. `additionalProperties: false` rejects unknown fields (including typos); `_id` is declared because it would otherwise be refused.

Numeric fields use `bsonType: "number"` for `gpa` and `grade`, because Python sends a whole number such as `4` as an integer and a decimal such as `3.62` as a double; both are valid GPA values. Counters and ranges use `"int"`, which PyMongo produces for ordinary Python integers.

#### `students`

```json
{
  "$jsonSchema": {
    "bsonType": "object",
    "title": "students",
    "required": ["student_id", "first_name", "last_name", "email", "date_of_birth",
                 "department", "academic_year", "enrollment_date", "is_active",
                 "created_at", "updated_at"],
    "additionalProperties": false,
    "properties": {
      "_id": { "bsonType": "objectId" },
      "student_id": { "bsonType": "string", "pattern": "^STU-[0-9]{4}-[0-9]{4}$" },
      "first_name": { "bsonType": "string", "minLength": 1, "maxLength": 50 },
      "last_name": { "bsonType": "string", "minLength": 1, "maxLength": 50 },
      "email": { "bsonType": "string", "maxLength": 254,
                 "pattern": "^[a-z0-9._%+-]+@[a-z0-9-]+([.][a-z0-9-]+)*[.][a-z]{2,}$" },
      "date_of_birth": { "bsonType": "date" },
      "gender": { "enum": ["male", "female", "other"] },
      "department": { "enum": ["Computer Science", "Mathematics", "Physics",
                               "Electrical Engineering", "Chemistry", "Biology"] },
      "academic_year": { "bsonType": "int", "minimum": 1, "maximum": 5 },
      "gpa": { "bsonType": "number", "minimum": 0, "maximum": 4 },
      "enrollment_date": { "bsonType": "date" },
      "is_active": { "bsonType": "bool" },
      "created_at": { "bsonType": "date" },
      "updated_at": { "bsonType": "date" }
    }
  }
}
```

#### `courses`

The capacity invariant (`enrolled_count ≤ maximum_capacity`) compares two fields of the same document, which `$jsonSchema` cannot express. It is added with an `$expr` clause combined with `$and`.

```json
{
  "$and": [
    {
      "$jsonSchema": {
        "bsonType": "object",
        "title": "courses",
        "required": ["course_id", "course_name", "department", "credits", "instructor",
                     "maximum_capacity", "enrolled_count", "semester", "academic_year",
                     "is_active", "created_at", "updated_at"],
        "additionalProperties": false,
        "properties": {
          "_id": { "bsonType": "objectId" },
          "course_id": { "bsonType": "string", "pattern": "^[A-Z]{2,4}[0-9]{3}$" },
          "course_name": { "bsonType": "string", "minLength": 1, "maxLength": 120 },
          "description": { "bsonType": "string", "maxLength": 1000 },
          "department": { "enum": ["Computer Science", "Mathematics", "Physics",
                                   "Electrical Engineering", "Chemistry", "Biology"] },
          "credits": { "bsonType": "int", "minimum": 1, "maximum": 12 },
          "instructor": { "bsonType": "string", "minLength": 1, "maxLength": 100 },
          "maximum_capacity": { "bsonType": "int", "minimum": 1, "maximum": 1000 },
          "enrolled_count": { "bsonType": "int", "minimum": 0 },
          "semester": { "enum": ["Fall", "Spring", "Summer"] },
          "academic_year": { "bsonType": "string", "pattern": "^[0-9]{4}-[0-9]{4}$" },
          "is_active": { "bsonType": "bool" },
          "created_at": { "bsonType": "date" },
          "updated_at": { "bsonType": "date" }
        }
      }
    },
    { "$expr": { "$lte": ["$enrolled_count", "$maximum_capacity"] } }
  ]
}
```

#### `enrollments`

```json
{
  "$jsonSchema": {
    "bsonType": "object",
    "title": "enrollments",
    "required": ["enrollment_id", "student_ref", "course_ref", "enrollment_date",
                 "semester", "academic_year", "status", "created_at", "updated_at"],
    "additionalProperties": false,
    "properties": {
      "_id": { "bsonType": "objectId" },
      "enrollment_id": { "bsonType": "string", "pattern": "^ENR-[0-9]{4}-[0-9]{6}$" },
      "student_ref": { "bsonType": "objectId" },
      "course_ref": { "bsonType": "objectId" },
      "enrollment_date": { "bsonType": "date" },
      "semester": { "enum": ["Fall", "Spring", "Summer"] },
      "academic_year": { "bsonType": "string", "pattern": "^[0-9]{4}-[0-9]{4}$" },
      "status": { "enum": ["enrolled", "completed", "dropped", "failed"] },
      "grade": { "bsonType": ["number", "null"], "minimum": 0, "maximum": 100 },
      "created_at": { "bsonType": "date" },
      "updated_at": { "bsonType": "date" }
    }
  }
}
```

### 7.3 Where each requirement is enforced

| Requirement | Mechanism | Layer |
|---|---|---|
| Required fields | `required` arrays | 1 (and application, for friendly messages) |
| Valid data types | `bsonType` | 1 |
| Valid GPA range | `minimum: 0`, `maximum: 4` on `gpa` | 1 |
| Valid course capacity | `maximum_capacity` 1–1000; `enrolled_count` ≥ 0; `$expr` forbids `enrolled_count > maximum_capacity` | 1 |
| Valid enrollment statuses | `enum` on `status` | 1; transitions (for example `completed` → `enrolled` is refused) in 3 |
| Valid references (type) | `bsonType: "objectId"` on `student_ref` and `course_ref` | 1 |
| Valid references (existence) | Application reads the student and the course before inserting | 3 |
| Duplicate business keys | Unique indexes on `student_id`, `email`, `course_id`, `enrollment_id` | 2 |
| Duplicate active enrollment | Partial unique index (Section 6.3) | 2 |
| Referential integrity | Insert-time checks, deletion policy, audit pipeline | 3 |
| Seats never oversold | Atomic conditional update plus `$expr` validator | 2/3 and 1 |

### 7.4 Capacity control under concurrency (decision D3)

**The problem.** The naive algorithm *count the active enrollments, compare with the capacity, then insert* is a check-then-act sequence. If two requests arrive for the last seat, both can count 39 of 40, both pass the check, and both insert, producing 41 enrollments in a 40-seat course.

**The design.** The check and the reservation are fused into one **atomic single-document update** on the course:

1. Application validates the request and reads the student and the course (existence, `is_active`), and copies `semester` and `academic_year` from the course.
2. **Reserve a seat** with a conditional update:
   - filter: `{ _id: course._id, is_active: true, $expr: { $lt: ["$enrolled_count", "$maximum_capacity"] } }`
   - update: `{ $inc: { enrolled_count: 1 }, $set: { updated_at: now } }`
   - If no document matched, the course is full or closed: the request ends with `409 Conflict`.
3. **Insert the enrollment** with status `enrolled`.
   - If the insert fails (typically `DuplicateKeyError` from the partial unique index), **release the seat** with `$inc: { enrolled_count: -1 }` and return `409`.
4. For status changes: leaving `enrolled` (to `dropped`, `completed`, `failed`) first updates the enrollment, then decrements the counter (guarded by `enrolled_count > 0`). Returning to `enrolled` repeats steps 2–3. Deleting an `enrolled` enrollment also decrements the counter.

MongoDB guarantees that a single-document update is atomic: the filter and the increment are evaluated together. With one seat left, the first request raises the counter to the maximum, and the second no longer matches the filter. Overbooking is impossible regardless of how many requests run in parallel.

**Defence in depth.** Even if a defect in the application issued an unconditional `$inc`, the `$expr` clause of the validator (Section 7.2) would reject any write that pushes `enrolled_count` above `maximum_capacity`.

**Failure behaviour.** The sequence spans two documents and is not atomic as a whole. The order of operations is chosen so that any failure between two steps leaves the counter **too high** (a seat shown as taken that is actually free), never too low (never overbooked). Such drift is detected by the reconciliation pipeline M1 (Section 8) and repaired by recomputing the counter. Because Atlas clusters are replica sets, steps 2–3 can alternatively be wrapped in a **multi-document transaction** (assumption A5), which removes the drift entirely at the price of slightly higher latency. The choice between the two will be made in Phase 4 after confirming transaction support on the selected Atlas tier.

### 7.5 Referential integrity

MongoDB has no foreign keys and no `ON DELETE` actions. Referential integrity is therefore a **contract between the application and the data**, made of three parts:

1. **At insertion.** The application verifies that the referenced student and course exist and are active before creating an enrollment. The client never supplies `semester` or `academic_year`; they come from the course.
2. **At deletion.** The deletion policy of Section 7.6 prevents the creation of orphans.
3. **By audit.** Pipeline M2 (Section 8) lists any enrollment whose student or course no longer exists. It is used in testing and can be run periodically in operation.

### 7.6 Deleting students and courses that have enrollments (decision D5)

**Policy: restrict, then deactivate.**

| Operation | Entity has **no** enrollments | Entity **has** enrollments |
|---|---|---|
| Delete a student | Allowed (hard delete, for example a data-entry error) | **Refused** with `409 Conflict`; the user is offered to set `is_active` to `false` |
| Delete a course | Allowed | **Refused** with `409 Conflict`; the course is deactivated, which closes registration and keeps history |
| Delete an enrollment | Allowed (administrative correction); counter decremented if status was `enrolled` | n/a |

**Alternatives rejected.**

- *Cascade delete.* Deleting a student would silently destroy grades and enrollment history. Academic records must normally be retained.
- *Set the reference to null.* An enrollment without a student or course carries no meaning and would violate the required-field rule.

**Concurrency.** For courses, the deactivation is itself a conditional update, and the seat-reservation filter requires `is_active: true`. Once a course is deactivated, no new seat can be reserved, so the subsequent check *"does any enrollment reference this course?"* (served by `ix_enrollments_course_status`) is stable and the delete is safe. For students, enrollment creation does not write to the student document, so a small window exists between the existence check and the insert. The window is closed in practice by deactivating the student before deleting and by having enrollment creation check `is_active`; any residual orphan is exposed by audit pipeline M2.

### 7.7 Error translation

| Condition | Source | HTTP status |
|---|---|---|
| Malformed or invalid payload | Application validators | `400 Bad Request` |
| Student, course, or enrollment not found | Application | `404 Not Found` |
| Referenced student or course missing at enrollment | Application | `422 Unprocessable Entity` |
| Duplicate key (business key, active enrollment) | `DuplicateKeyError`, code 11000 | `409 Conflict` |
| Course full or closed | Conditional update matched nothing | `409 Conflict` |
| Deletion refused by policy | Application | `409 Conflict` |
| Database validator rejected the write (code 121) | Defect: application validation passed | `500`, logged with details |
| Database unreachable or no primary available | `ServerSelectionTimeoutError`, `ConnectionFailure` | `503 Service Unavailable` |

---

## 8. Query Design

Ten application queries (Q1–Q10) and two integrity-audit pipelines (M1–M2) are specified below. They are written in mongosh syntax; PyMongo uses the same structures as Python dictionaries and lists. Parameters (department name, threshold, term) are shown with example values.

**About the expected outputs.** Every "expected output" below is **illustrative**: it describes the shape and meaning of the result, with placeholder values. None of these queries has been executed. Real results and `explain()` plans will be recorded in Phase 8.

Pipelines that use `$setWindowFields` or `$lookup` with both `localField` and `pipeline` require MongoDB 5.0 or later, which every current Atlas cluster satisfies.

### Q1. Students of a department

- **Objective.** List the active students of one department, in alphabetical order, for the student list and its department filter.
- **Collections.** `students`.
- **Index.** `ix_students_department_year` (equality on `department`); the small result set is sorted in memory.

```javascript
db.students.find(
  { department: "Computer Science", is_active: true },
  { _id: 0, student_id: 1, first_name: 1, last_name: 1, email: 1, academic_year: 1, gpa: 1 }
).sort({ last_name: 1, first_name: 1 })
```

- **Expected output (illustrative).** A list of student summaries, one document per student of the department, ordered by last name then first name.

### Q2. Students with a GPA above a threshold

- **Objective.** Find high-performing students (for example GPA ≥ 3.5), best first.
- **Collections.** `students`.
- **Index.** `ix_students_gpa_desc` (range scan on the index, already in the requested order).

```javascript
db.students.find(
  { gpa: { $gte: 3.5 } },
  { _id: 0, student_id: 1, first_name: 1, last_name: 1, department: 1, gpa: 1 }
).sort({ gpa: -1 })
```

- **Expected output (illustrative).** Student summaries with `gpa` of 3.5 or more in descending order. Students without a GPA (new students) never match a numeric comparison and are excluded.

### Q3. Number of students per department

- **Objective.** Department headcount for the Overview and Analytics pages.
- **Collections.** `students`.

```javascript
db.students.aggregate([
  { $group: { _id: "$department", student_count: { $sum: 1 } } },
  { $project: { _id: 0, department: "$_id", student_count: 1 } },
  { $sort: { student_count: -1, department: 1 } }
])
```

- **Expected output (illustrative).** One document per department, for example `{ department: "<name>", student_count: <n> }`, largest department first. Departments without students do not appear.

### Q4. Average GPA per department

- **Objective.** Compare academic performance across departments.
- **Collections.** `students`.

```javascript
db.students.aggregate([
  { $match: { gpa: { $exists: true } } },
  { $group: {
      _id: "$department",
      average_gpa: { $avg: "$gpa" },
      highest_gpa: { $max: "$gpa" },
      students_with_gpa: { $sum: 1 } } },
  { $project: {
      _id: 0,
      department: "$_id",
      average_gpa: { $round: ["$average_gpa", 2] },
      highest_gpa: 1,
      students_with_gpa: 1 } },
  { $sort: { average_gpa: -1 } }
])
```

- **Expected output (illustrative).** One document per department with the rounded average, the highest GPA, and how many students contributed to the average. The explicit `$match` makes the denominator visible (students without a GPA are not counted).

### Q5. Courses ranked by enrollment count (uses `$lookup`)

- **Objective.** Rank the courses of a term by current demand, with their fill rate. Ties receive the same rank.
- **Collections.** `enrollments` (aggregated), then `courses` (joined).
- **Indexes.** `ix_enrollments_term_status` for the `$match` and `$group`; the join uses the `_id` index of `courses`.

```javascript
db.enrollments.aggregate([
  { $match: { academic_year: "2025-2026", status: "enrolled" } },
  { $group: { _id: "$course_ref", enrollment_count: { $sum: 1 } } },
  { $setWindowFields: {
      sortBy: { enrollment_count: -1 },
      output: { rank: { $rank: {} } } } },
  { $lookup: { from: "courses", localField: "_id", foreignField: "_id", as: "course" } },
  { $unwind: "$course" },
  { $project: {
      _id: 0,
      rank: 1,
      course_id: "$course.course_id",
      course_name: "$course.course_name",
      department: "$course.department",
      enrollment_count: 1,
      maximum_capacity: "$course.maximum_capacity",
      fill_rate_percent: { $round: [
        { $multiply: [ { $divide: ["$enrollment_count", "$course.maximum_capacity"] }, 100 ] }, 1 ] } } },
  { $sort: { rank: 1, course_id: 1 } },
  { $limit: 10 }
])
```

- **Expected output (illustrative).** At most ten documents such as `{ rank: 1, course_id: "<id>", course_name: "<name>", department: "<dept>", enrollment_count: <n>, maximum_capacity: <n>, fill_rate_percent: <p> }`. The grouping is done **before** the join so that the join runs once per course, not once per enrollment.

### Q6. Students enrolled in several courses (uses `$lookup`)

- **Objective.** Identify students taking two or more courses in the same term (workload and advising).
- **Collections.** `enrollments` (aggregated), `students` and `courses` (joined).
- **Indexes.** `ix_enrollments_term_status`; joins on `_id`.

```javascript
db.enrollments.aggregate([
  { $match: { academic_year: "2025-2026", semester: "Fall", status: "enrolled" } },
  { $group: { _id: "$student_ref", course_count: { $sum: 1 }, course_refs: { $push: "$course_ref" } } },
  { $match: { course_count: { $gte: 2 } } },
  { $lookup: { from: "students", localField: "_id", foreignField: "_id", as: "student" } },
  { $unwind: "$student" },
  { $lookup: { from: "courses", localField: "course_refs", foreignField: "_id", as: "course_details" } },
  { $project: {
      _id: 0,
      student_id: "$student.student_id",
      full_name: { $concat: ["$student.first_name", " ", "$student.last_name"] },
      department: "$student.department",
      course_count: 1,
      courses: "$course_details.course_id" } },
  { $sort: { course_count: -1, student_id: 1 } }
])
```

- **Expected output (illustrative).** One document per student with at least two active enrollments in the term, giving the number of courses and the list of course codes. Because the partial unique index forbids a duplicate active enrollment, the count is the number of **distinct** courses.

### Q7. Enrollment distribution by semester

- **Objective.** Show how enrollments are spread across terms and statuses, with each term's share of the total.
- **Collections.** `enrollments`.
- **Index.** `ix_enrollments_term_status` contains all three grouped fields, so the pipeline can be answered from the index alone.

```javascript
db.enrollments.aggregate([
  { $group: {
      _id: { academic_year: "$academic_year", semester: "$semester", status: "$status" },
      n: { $sum: 1 } } },
  { $group: {
      _id: { academic_year: "$_id.academic_year", semester: "$_id.semester" },
      total: { $sum: "$n" },
      by_status: { $push: { k: "$_id.status", v: "$n" } } } },
  { $project: {
      _id: 0,
      academic_year: "$_id.academic_year",
      semester: "$_id.semester",
      total: 1,
      by_status: { $arrayToObject: "$by_status" } } },
  { $setWindowFields: {
      sortBy: { academic_year: 1, semester: 1 },
      output: { grand_total: { $sum: "$total", window: { documents: ["unbounded", "unbounded"] } } } } },
  { $addFields: { share_percent: { $round: [ { $multiply: [ { $divide: ["$total", "$grand_total"] }, 100 ] }, 1 ] } } },
  { $project: { grand_total: 0 } },
  { $sort: { academic_year: 1, semester: 1 } }
])
```

- **Expected output (illustrative).** One document per term, for example `{ academic_year: "2025-2026", semester: "Fall", total: <n>, by_status: { enrolled: <n>, dropped: <n> }, share_percent: <p> }`. The shares of all terms add up to about 100 (rounding).

### Q8. Courses with available capacity

- **Objective.** List the open courses of a term that still have seats, most available first (the list shown when enrolling a student).
- **Collections.** `courses`.
- **Index.** `ix_courses_term_department` narrows the candidates by term. The comparison `enrolled_count < maximum_capacity` compares two fields of the same document and cannot use an index, so it is evaluated on the already-narrowed set.

```javascript
db.courses.aggregate([
  { $match: {
      academic_year: "2025-2026",
      semester: "Fall",
      is_active: true,
      $expr: { $lt: ["$enrolled_count", "$maximum_capacity"] } } },
  { $addFields: { available_seats: { $subtract: ["$maximum_capacity", "$enrolled_count"] } } },
  { $project: { _id: 0, course_id: 1, course_name: 1, instructor: 1,
                maximum_capacity: 1, enrolled_count: 1, available_seats: 1 } },
  { $sort: { available_seats: -1, course_id: 1 } }
])
```

- **Expected output (illustrative).** Courses with `available_seats` greater than zero, plus the computed number of free seats. Full or inactive courses are absent.

### Q9. Transcript of one student (uses `$lookup`)

- **Objective.** Show every enrollment of one student with the course details, for the student detail view.
- **Collections.** `students`, `enrollments`, `courses`.
- **Indexes.** `uq_students_student_id`, then `ix_enrollments_student_term`, then the `_id` index of `courses`.

```javascript
db.students.aggregate([
  { $match: { student_id: "STU-2025-0001" } },
  { $lookup: { from: "enrollments", localField: "_id", foreignField: "student_ref", as: "enrollment" } },
  { $unwind: "$enrollment" },
  { $lookup: { from: "courses", localField: "enrollment.course_ref", foreignField: "_id", as: "course" } },
  { $unwind: "$course" },
  { $project: {
      _id: 0,
      student_id: 1,
      full_name: { $concat: ["$first_name", " ", "$last_name"] },
      academic_year: "$enrollment.academic_year",
      semester: "$enrollment.semester",
      course_id: "$course.course_id",
      course_name: "$course.course_name",
      credits: "$course.credits",
      status: "$enrollment.status",
      grade: "$enrollment.grade" } },
  { $sort: { academic_year: 1, semester: 1, course_id: 1 } }
])
```

- **Expected output (illustrative).** One document per enrollment of the student, ordered chronologically. A student with no enrollment produces an empty result (see Q10 for that case).

### Q10. Active students without any enrollment (uses `$lookup`)

- **Objective.** Find students who are not registered in any course (anti-join), for follow-up by the administration.
- **Collections.** `students`, `enrollments`.
- **Index.** `ix_enrollments_student_term`. The inner pipeline stops at the first match, so the join costs one index probe per student.

```javascript
db.students.aggregate([
  { $match: { is_active: true } },
  { $lookup: {
      from: "enrollments",
      localField: "_id",
      foreignField: "student_ref",
      pipeline: [ { $limit: 1 }, { $project: { _id: 1 } } ],
      as: "any_enrollment" } },
  { $match: { any_enrollment: { $size: 0 } } },
  { $project: { _id: 0, student_id: 1, first_name: 1, last_name: 1, department: 1, academic_year: 1 } },
  { $sort: { department: 1, last_name: 1 } }
])
```

- **Expected output (illustrative).** Student summaries for active students that have no enrollment document of any status.

### M1. Reconciliation of the seat counter

- **Objective.** Detect drift between `courses.enrolled_count` and the real number of `enrolled` enrollments (Section 7.4). The pipeline starts from `courses` so that a course whose counter is positive but which has no active enrollment is also reported.
- **Collections.** `courses`, `enrollments`.
- **Index.** `ix_enrollments_course_status`.

```javascript
db.courses.aggregate([
  { $lookup: {
      from: "enrollments",
      let: { cid: "$_id" },
      pipeline: [
        { $match: { status: "enrolled", $expr: { $eq: ["$course_ref", "$$cid"] } } },
        { $count: "n" } ],
      as: "actual" } },
  { $addFields: { actual_count: { $ifNull: [ { $first: "$actual.n" }, 0 ] } } },
  { $match: { $expr: { $ne: ["$actual_count", "$enrolled_count"] } } },
  { $project: { _id: 0, course_id: 1, enrolled_count: 1, actual_count: 1 } }
])
```

- **Expected output (illustrative).** An empty result when everything is consistent; otherwise one document per inconsistent course showing the stored counter and the recomputed value.

### M2. Orphan detection

- **Objective.** List enrollments whose student or course no longer exists (referential-integrity audit, Section 7.5).
- **Collections.** `enrollments`, `students`, `courses`.
- **Indexes.** Joins on the `_id` indexes of `students` and `courses`.

```javascript
db.enrollments.aggregate([
  { $lookup: { from: "students", localField: "student_ref", foreignField: "_id", as: "s" } },
  { $lookup: { from: "courses",  localField: "course_ref",  foreignField: "_id", as: "c" } },
  { $match: { $or: [ { s: { $size: 0 } }, { c: { $size: 0 } } ] } },
  { $project: {
      _id: 0,
      enrollment_id: 1,
      student_missing: { $eq: [ { $size: "$s" }, 0 ] },
      course_missing: { $eq: [ { $size: "$c" }, 0 ] } } }
])
```

- **Expected output (illustrative).** An empty result when the data is consistent; otherwise one document per orphan, flagging which side is missing.

### Summary of the query set

| Query | Requirement covered | Technique |
|---|---|---|
| Q1 | Students by department | `find` + projection + sort |
| Q2 | GPA above a threshold | `find` with range on an index |
| Q3 | Students per department | `$group` |
| Q4 | Average GPA per department | `$group` with `$avg` |
| Q5 | Courses ranked by enrollment | `$group`, `$setWindowFields` (rank), **`$lookup`** |
| Q6 | Students in several courses | `$group`, **two `$lookup`s** |
| Q7 | Distribution by semester | two-level `$group`, window total |
| Q8 | Courses with available capacity | `$expr` field comparison |
| Q9 | Student transcript | chained **`$lookup`s** |
| Q10 | Students without enrollment | **`$lookup` anti-join** |
| M1, M2 | Integrity audits | `$lookup` with sub-pipeline |

---

## 9. Cloud Architecture

### 9.1 Overview

The system follows a classic three-tier layout, with the database hosted as a managed service in the cloud. Only the Python server is allowed to reach MongoDB Atlas; the browser talks to the Python API in JSON over HTTP.

```mermaid
flowchart LR
    subgraph Client["Browser (untrusted zone)"]
        FE["Vanilla Frontend<br/>HTML, CSS, ES6 modules"]
    end

    subgraph Server["Application server (trusted zone)"]
        API["Python HTTP API<br/>http.server + custom router"]
        PM["PyMongo<br/>connection pool"]
        ENV[".env file<br/>MONGODB_URI, never sent to the browser"]
    end

    subgraph Atlas["MongoDB Atlas (cloud)"]
        subgraph DB["Database: university_db"]
            S[("students")]
            C[("courses")]
            E[("enrollments")]
        end
    end

    FE -- "fetch: JSON over HTTP" --> API
    API --> PM
    ENV -. "read once at startup" .-> API
    PM -- "TLS, mongodb+srv" --> DB
    E -- "student_ref" --> S
    E -- "course_ref" --> C
```

### 9.2 Path of a request

1. The user acts in the single-page interface; a JavaScript module calls the API with `fetch` (for example `POST /api/enrollments`).
2. The Python router parses and validates the request (application layer, Section 7.1).
3. A service function applies the business rules and calls PyMongo, which sends the operation to Atlas over an encrypted connection.
4. Atlas applies document validation and index constraints, executes the operation, and answers.
5. The service translates the outcome (including database errors, Section 7.7) into an HTTP status and a JSON body, and the router returns it to the browser.

### 9.3 Why the frontend must never access the database directly

| Reason | Explanation |
|---|---|
| **Credential exposure** | Anything delivered to a browser, including JavaScript source, is readable by every visitor. A connection string embedded in the frontend gives anyone full access to the database with the privileges of that database user. |
| **No place to enforce business rules** | Capacity control, duplicate prevention, deletion policy, and reference checks (Sections 7.4–7.6) are server-side logic. A client that writes straight to the database could skip all of them. |
| **No authorization or auditing point** | The API is the only place where requests can be authenticated, authorised, logged, and rate-limited. |
| **Network exposure** | Atlas restricts connections with an IP access list. Browsers connect from arbitrary addresses, so direct access would require opening the cluster to the whole internet. |
| **Protocol** | Browsers cannot speak the MongoDB wire protocol. Reaching Atlas would require an additional HTTP layer in front of it, which brings back the problems above unless it is a controlled server of our own. |
| **Coupling** | The frontend would depend on the physical schema. With an API, the schema can evolve (for example a new index or field) without changing the client contract. |

### 9.4 How Python and PyMongo communicate with Atlas

- **Connection string.** Atlas provides a `mongodb+srv://` URI. The `+srv` form resolves the cluster's nodes through DNS and enables **TLS** by default, so data is encrypted in transit. Recent PyMongo releases include the DNS library this form needs; this will be confirmed in Phase 3 (if a separate package turned out to be required, it would be submitted for approval first, as the project rules demand).
- **One client per process.** A single `MongoClient` is created at startup and shared. It maintains a **connection pool** and a background monitor of the replica-set topology, so each request borrows an already-open connection instead of paying the cost of a TLS handshake. `MongoClient` is thread-safe, which matters because the server handles requests concurrently.
- **Timeouts.** A short `serverSelectionTimeoutMS` (a few seconds) makes the API fail fast with a clear error when no suitable server is reachable, instead of hanging the request.
- **Retryable operations.** Atlas URIs enable retryable writes and reads by default. The driver retries a transient failure (for example during a primary election) once, transparently, for operations that are safe to retry.
- **Server-side only.** The URI, user, and password exist only in the server process.

### 9.5 Protecting credentials with environment variables

| Measure | Effect |
|---|---|
| Credentials live in a **`.env` file** loaded at startup by `python-dotenv` | Secrets are not written in source code |
| `.env` is listed in `.gitignore`; only `.env.example` (placeholders) is committed | Secrets never reach the repository history |
| The frontend never receives the URI, and no API endpoint returns it | The browser cannot learn it, even through error messages |
| The database user has **least privilege**: `readWrite` on `university_db` only, not an administrator role | A leaked credential cannot touch other databases or manage the cluster |
| Atlas **IP access list** limited to the machines that run the server | A leaked credential is useless from other networks |
| Logs and health responses contain **no connection string** | Diagnostics do not become a leak |
| Special characters in the password are URL-encoded in the URI | Prevents malformed URIs and confusing authentication errors |

### 9.6 Handling connection errors

| Situation | Typical PyMongo signal | Application behaviour |
|---|---|---|
| Missing or malformed configuration | Missing environment variable, `InvalidURI` | Fail at startup with a precise message (naming the variable, never printing its value) |
| Cluster unreachable, no primary, wrong network access | `ServerSelectionTimeoutError`, `ConnectionFailure` | `503 Service Unavailable` with a generic message; details logged server-side |
| Authentication failure | `OperationFailure` (authentication) | `500`, logged; never echoed to the client |
| Transient failure during a primary election | `AutoReconnect` (after the driver's own retry) | `503`; the client may retry the request |
| Constraint violation | `DuplicateKeyError`, `WriteError` | `409` / `500` as in Section 7.7 |

The **database health endpoint** (`GET /api/health/database`) runs a lightweight `ping` command and reports the status, the latency, and the server version. The frontend polls it to drive the connection indicator in the top bar. Non-idempotent writes are never retried blindly at the application level, to avoid creating two enrollments from one click; the unique indexes would catch the duplicate, but the user would still receive a misleading error.

### 9.7 Availability and scalability

- **Availability.** An Atlas cluster is a **replica set** of (by default) three nodes holding copies of the data. If the primary fails, the remaining nodes elect a new one automatically, typically within seconds, and the driver follows the change without reconfiguration. The unique indexes, validators, and conditional updates behave identically after a failover.
- **Vertical scalability.** The cluster tier (CPU, memory, storage) can be raised from the Atlas console without application changes. The free shared tier is sufficient for development and a demonstration (storage is limited to roughly half a gigabyte, and throughput and connections are capped); a dedicated tier would be chosen for production.
- **Horizontal scalability.** Sharding is available when data or throughput outgrow one replica set. This application is far below that point, but the design does not prevent it: the high-volume collection, `enrollments`, has a natural candidate shard key (`course_ref` or a term-based key) and no cross-collection operation depends on documents sharing a node, apart from the `$lookup` joins, which Atlas supports on sharded clusters.
- **Operational features.** Atlas provides monitoring, alerting, and (on dedicated tiers) automated backups. These are one reason for choosing a managed service rather than a self-hosted server.
- **Application tier.** The Python server is stateless apart from its connection pool, so several instances could run in parallel against the same cluster; the atomic seat reservation (Section 7.4) remains correct under that parallelism.

---

## 10. Technical Justifications

### 10.1 Summary of decisions

| ID | Decision | Alternatives considered | Main reason |
|---|---|---|---|
| D1 | References use `_id` (ObjectId); business keys are separate unique fields | Reference business keys; business key as `_id` | Business keys stay correctable without cascading updates |
| D2 | Separate `enrollments` collection with references | Embedded arrays in student or course; embedded copies | Both query directions and frequent status updates (Section 5.2) |
| D3 | Seat reservation by atomic conditional update on `enrolled_count` | Count-then-insert; transactions only | Correct under concurrency, simple, with a validator as safety net |
| D4 | Partial unique index on (student, course, term) for `status: "enrolled"` | Application check only; full unique index | Atomic duplicate prevention while preserving history |
| D5 | Restrict deletion when enrollments exist; deactivate instead | Cascade; set null | Academic records must be preserved |
| D6 | Strict `$jsonSchema` validators with `additionalProperties: false` and one `$expr` | Application-only validation; lenient schema | Last line of defence for integrity; typos in field names rejected |
| D7 | Maintained counter `enrolled_count` | Count enrollments on demand | Single-document atomicity and cheap capacity queries |
| D8 | Statistics computed by aggregation, not stored | Stored, periodically refreshed statistics | Always consistent with the data; no refresh job |
| D9 | Twelve indexes, each tied to a query or rule | Index every field; index nothing | Read benefit with bounded write overhead (Section 6.4) |
| D10 | `semester` and `academic_year` copied into enrollments from the course | Join to the course on every term query | Join-free term statistics and a single-collection duplicate rule |

### 10.2 Limitations and possible evolution

- **Offerings.** A course document is one offering (assumption A3). If the same course had to be reused each year, a separate `offerings` collection would be introduced between courses and enrollments.
- **Instructors.** The instructor is a string. A separate collection would be needed if instructor data (office, e-mail, workload) were required.
- **GPA computation.** `gpa` is an input attribute. Computing it from grades and credits would require a grade-point mapping and a recomputation rule.
- **Non-atomic multi-document operations.** Enrollment creation touches two documents. The ordering of the steps makes failures safe (never oversold), and transactions can remove the remaining drift (Section 7.4).
- **Search.** Name search uses anchored prefix matching on the `last_name`, `first_name` index. Free-text or fuzzy search would call for a text index or Atlas Search.
- **Validator evolution.** `additionalProperties: false` means new fields require a `collMod` of the validator. This is a deliberate trade for stricter integrity.

### 10.3 Conclusion

The design models the university domain with three collections and references, protects integrity with validators, unique and partial unique indexes, and atomic updates, and answers every required query through index-supported plans. The most delicate rules, no oversold course and no duplicate active enrollment, are enforced by atomic database mechanisms rather than by application checks alone. Cloud access is confined to a Python server that holds the credentials. The claims about performance are to be confirmed experimentally in Phase 8; the claims about integrity will be tested in Phases 4 and 8 against the real Atlas cluster.

---

## Appendix A — Phase 3 Implementation Plan

*Phase 3 follows the development plan: Python environment and MongoDB Atlas configuration. It begins only after this design is approved.*

### A.1 Files to implement

| File | Content in Phase 3 |
|---|---|
| `backend/config.py` | Load and validate `MONGODB_URI`, `MONGODB_DATABASE`, `HOST`, `PORT` from the environment (via `python-dotenv`), with clear errors that never print secret values |
| `backend/database.py` | Single `MongoClient`, database accessor, `ping`, idempotent creation of collections with validators, idempotent creation of indexes, collection information (counts, sizes, index list) |
| `backend/schema.py` *(proposed new file, needs approval)* | The validators of Section 7.2 and the index definitions of Section 6.2 kept as data, so that `database.py` stays short. If the structure must remain unchanged, these definitions go inside `database.py` instead |
| `.env` *(local only, git-ignored)* | The real Atlas connection values, created from `.env.example` |

`database.py` will expose a small command-line entry point (`python -m backend.database`) that runs the initialisation and the connection tests. No other file changes are planned in Phase 3; the frontend is untouched.

### A.2 MongoDB Atlas configuration required

1. Create an Atlas project and a cluster (free shared tier for development; record the region and the MongoDB version shown in the console).
2. Create a **database user** with the `readWrite` role on `university_db` only, a strong generated password, and no administrator role.
3. Configure **Network Access** with the public IP address of the development machine. Opening the list to every address (`0.0.0.0/0`) is not used.
4. Copy the **`mongodb+srv://` connection string** into `.env` (`MONGODB_URI`), URL-encoding special characters of the password, and set `MONGODB_DATABASE=university_db`.
5. Confirm that the cluster is a replica set and whether multi-document transactions are available on the chosen tier (assumption A5).

### A.3 Indexes to create

| Collection | Index names |
|---|---|
| `students` | `uq_students_student_id`, `uq_students_email`, `ix_students_department_year`, `ix_students_gpa_desc`, `ix_students_name` |
| `courses` | `uq_courses_course_id`, `ix_courses_term_department` |
| `enrollments` | `uq_enrollments_enrollment_id`, `uq_enrollments_active_student_course_term`, `ix_enrollments_student_term`, `ix_enrollments_course_status`, `ix_enrollments_term_status` |

### A.4 Database functions, in implementation order

1. Settings loader with validation (`config.py`).
2. Client factory with timeouts and a shared instance.
3. `ping` and server-information function (needed by the health endpoint later).
4. Database accessor.
5. Collection initialiser: create each collection with its validator, or update the validator with `collMod` if the collection already exists; safe to run repeatedly.
6. Index initialiser: create each index by name; safe to run repeatedly.
7. Collection information function: document count, storage size, and index list per collection (feeds the Database view).
8. Clean shutdown of the client.

### A.5 How the connection and setup will be tested

Each test states what it proves; results will be reported from real runs, not assumed.

| # | Test | Passing criterion |
|---|---|---|
| T1 | Start with a missing variable | Clear error naming the variable; value never printed |
| T2 | `ping` against Atlas | The command returns `ok: 1`; latency recorded |
| T3 | Read server version and topology | Version and replica-set information recorded for the report |
| T4 | Run the collection initialiser, then list collections | Three collections exist; each reports its validator options |
| T5 | List indexes of each collection | All twelve indexes of A.3 exist with the specified options (including the partial filter) |
| T6 | Run the initialisers a second time | No error, no duplicate index (idempotency) |
| T7 | Attempt to insert one deliberately invalid student | The write is rejected with a document-validation error; nothing is stored |
| T8 | Use a wrong password, then an unreachable address | Client reports the failure within the timeout; message contains no secret |
| T9 | Inspect logs and console output | No connection string or password appears |

Duplicate-key behaviour, capacity control, and counter reconciliation need test documents and are verified in Phase 4 (API tests), with the test data removed afterwards.

### A.6 Decisions to confirm before implementation

Defaults are proposed so that work can proceed on a simple "approved".

| # | Decision | Proposed default |
|---|---|---|
| 1 | GPA scale | 0.0–4.0 |
| 2 | Renamed fields `gpa`, `student_ref`, `course_ref` (Section 3.3) | Keep the renames |
| 3 | Department and semester enumerations | As listed in Section 2, editable later with `collMod` |
| 4 | Capacity safety | Atomic update with compensation; switch to transactions if the chosen tier supports them and the extra latency is acceptable |
| 5 | New file `backend/schema.py` | Approved, to keep `database.py` readable |

---

## Appendix B — Implementation notes (backend completion)

*Added when the backend was implemented. The design decisions above are unchanged; this appendix records how they were realised and the few points where the implementation had to settle an ambiguity.*

### B.1 Status of the design

Sections 2, 3, 6 and 7 are implemented as written: the three collections, the `$jsonSchema` validators (`backend/schema.py`), the twelve indexes with the partial unique index of section 6.3, the atomic conditional seat reservation of section 7.4 (with compensation, not transactions: decision 4 of A.6), the restrict-then-deactivate policy of section 7.6 and the error translation table of section 7.7. Queries Q1–Q10, M1 and M2 are implemented in `backend/services/analytics_service.py`; results measured against a real server are produced by the test suite, not claimed here.

### B.2 Canonical names resolved

| Item | Before | Canonical |
|---|---|---|
| Database name | `ubma_cloud` (README), `university_cloud` (`.env`), `university_db` (design) | `university_db` (this document) |
| Host / port variables | `HOST`, `PORT` (`.env.example`); `API_HOST`, `API_PORT` (`.env`) | `HOST`, `PORT`; the `API_*` names are still read as a fallback |
| Legacy scripts | `student_id`/`course_code`/`level`/`status` schema | Replaced; the design schema is authoritative |

### B.3 Frontend contract (API adapter)

The existing frontend predates the final schema and uses different field names. The API accepts both spellings and returns both, so the frontend did not have to be redesigned:

| Frontend field | Schema field | Notes |
|---|---|---|
| `name` | `course_name` | both returned; either accepted |
| `max_capacity` | `maximum_capacity` | both returned; either accepted |
| `current_enrollment` | `enrolled_count` | read-only; any client value is ignored |
| `semester: "Fall 2025"` | `semester: "Fall"` + `academic_year: "2025-2026"` | the label is parsed on input and produced on output; the raw values are returned as `term` and `academic_year`. Convention: Fall belongs to the academic year that starts in its year, Spring and Summer to the one that ends in it |
| Enrollment `student_id`, `course_id`, `student_name`, `course_name` | `student_ref`, `course_ref` (ObjectId) | resolved with `$lookup` on read; accepted as business keys on write |
| Enrollment `semester`, `academic_year` sent by the form | copied from the course | client values are ignored (decision D10); the form sent the student's year of study as `academic_year`, which has a different meaning |

### B.4 Deviations and additions

1. **`date_of_birth` and `gender` on the student form.** `date_of_birth` is required by section 2.2 but the existing form had no such field, so two inputs were added to the form (the only visual change to the frontend).
2. **Status `failed`** is part of section 2.4 and was added to the enrollment form and filter.
3. **Grade scale.** The schema allows 0–100; the form limits input to 0–20 (Algerian scale). Both are accepted by the API; the form constraint is a presentation choice.
4. **Allowed status transitions** (section 7.3 only names `completed → enrolled` as refused): `enrolled → dropped | completed | failed`, `dropped → enrolled`, `completed ↔ failed`. A grade is accepted only for `completed` and `failed`.
5. **Term lock.** A course's semester or academic year cannot change once it has enrollments, because their copy of the term would diverge.
6. **Business identifiers** `STU-YYYY-NNNN` and `ENR-YYYY-NNNNNN` are generated by the server (maximum existing value of the current year plus one, retried on a unique-key collision); no counter collection was added. `CS-301`-style input is normalised to `CS301`.
7. **Course deletion with history** deactivates the course and answers `409` (section 7.6). Student deletion with history only answers `409`; the interface then offers to deactivate.
8. **`backend/schema.py`** was added (approved by default in A.6, decision 5). `backend/utils/` also gained `terms.py`, `identifiers.py` and `routing.py`, and `backend/validators/` gained `common.py`.
9. **Existing databases.** `setup_database.py` refuses to touch a collection that contains documents violating the validator (for example data of the old simplified schema) and reports them; legacy indexes are reported and are only dropped with `--drop-legacy-indexes`.
