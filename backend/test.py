# ==========================================
# 1. STUDENTS
# ==========================================

# CREATE STUDENT
POST /students
Content-Type: application/json

{
  "student_id": "STU-TEST-100",
  "first_name": "Ahmed",
  "last_name": "Benali",
  "email": "ahmed.test100@example.com",
  "department": "Computer Science",
  "year": 1,
  "GPA": 14.5,
  "is_active": true
}

# READ ALL STUDENTS
GET /students

# READ / SEARCH STUDENTS
GET /students?search=Ahmed

# UPDATE STUDENT (PUT)
PUT /students/{STUDENT_ID}

{
  "student_id": "STU-TEST-100",
  "first_name": "Ahmed",
  "last_name": "Benali",
  "email": "ahmed.updated@example.com",
  "department": "Computer Science",
  "year": 2,
  "GPA": 15.5,
  "is_active": true
}

# PARTIAL UPDATE (PATCH)
PATCH /students/{STUDENT_ID}

{
  "GPA": 16.0
}

# DELETE / DEACTIVATE STUDENT
DELETE /students/{STUDENT_ID}


# ==========================================
# 2. COURSES
# ==========================================

# CREATE COURSE
POST /courses
Content-Type: application/json

{
  "course_id": "CS-TEST-100",
  "name": "Database Systems",
  "department": "Computer Science",
  "term": "Semester 1",
  "academic_year": "2026-2027",
  "maximum_capacity": 30,
  "enrolled_count": 0,
  "is_active": true
}

# READ ALL COURSES
GET /courses

# READ ACTIVE COURSES
GET /courses?is_active=true

# UPDATE COURSE
PUT /courses/{COURSE_ID}

{
  "course_id": "CS-TEST-100",
  "name": "Advanced Database Systems",
  "department": "Computer Science",
  "term": "Semester 1",
  "academic_year": "2026-2027",
  "maximum_capacity": 40,
  "enrolled_count": 0,
  "is_active": true
}

# PARTIAL UPDATE
PATCH /courses/{COURSE_ID}

{
  "maximum_capacity": 50
}

# DELETE / DEACTIVATE COURSE
DELETE /courses/{COURSE_ID}


# ==========================================
# 3. ENROLLMENTS
# ==========================================

# CREATE ENROLLMENT
POST /enrollments
Content-Type: application/json

{
  "enrollment_id": "ENR-TEST-100",
  "student_ref": "STUDENT_MONGODB_OBJECT_ID",
  "course_ref": "COURSE_MONGODB_OBJECT_ID",
  "semester": "Semester 1",
  "academic_year": "2026-2027",
  "status": "enrolled",
  "grade": null
}

# READ ALL ENROLLMENTS
GET /enrollments

# READ ENROLLMENT BY ID
GET /enrollments/{ENROLLMENT_ID}

# UPDATE ENROLLMENT STATUS
PATCH /enrollments/{ENROLLMENT_ID}

{
  "status": "completed"
}

# UPDATE ENROLLMENT GRADE
PATCH /enrollments/{ENROLLMENT_ID}

{
  "grade": 15.5
}

# DELETE / CANCEL ENROLLMENT
DELETE /enrollments/{ENROLLMENT_ID}


# ==========================================
# 4. BUSINESS RULE TESTS
# ==========================================

# TEST 1: DUPLICATE ENROLLMENT
# Submit the same student/course enrollment twice.
# Expected: HTTP 409 Conflict.

# TEST 2: COURSE CAPACITY
# Set maximum_capacity to 1.
# Enroll one student, then try to enroll another.
# Expected: second enrollment rejected.

# TEST 3: NON-EXISTENT STUDENT
# Try enrolling a student whose ID does not exist.
# Expected: request rejected.

# TEST 4: NON-EXISTENT COURSE
# Try enrolling a student in a course whose ID does not exist.
# Expected: request rejected.

# TEST 5: DELETE STUDENT WITH HISTORY
# Try deleting a student who has enrollments.
# Expected: restricted deletion or deactivation.

# TEST 6: READ NON-EXISTENT RECORD
GET /students/INVALID_ID
# Expected: HTTP 404 Not Found.