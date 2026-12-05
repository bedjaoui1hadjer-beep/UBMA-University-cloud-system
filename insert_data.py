"""Insert sample data through the same service layer the API uses.

Because it goes through the services, every rule applies (validators, unique keys, seat
counter, no duplicate active enrollment) and the data is consistent. Re-running is safe: records
whose business key already exists are skipped. Nothing is ever deleted.

    python setup_database.py     # once, first
    python insert_data.py
"""

from __future__ import annotations

import sys

from pymongo.errors import PyMongoError

from backend import database
from backend.config import ConfigError, get_settings
from backend.services import course_service, enrollment_service, student_service
from backend.utils.exceptions import ApiError

# (student_id, first, last, email, date_of_birth, gender, department, year, gpa, enrolled_on)
STUDENTS = [
    ("STU-2025-0001", "Amina", "Benali", "amina.benali@univ-annaba.dz", "2002-04-17", "female", "Computer Science", 4, 3.62, "2021-09-15"),
    ("STU-2025-0002", "Yacine", "Khelifi", "yacine.khelifi@univ-annaba.dz", "2001-11-03", "male", "Computer Science", 5, 3.15, "2020-09-14"),
    ("STU-2025-0003", "Sara", "Mansouri", "sara.mansouri@univ-annaba.dz", "2003-02-21", "female", "Computer Science", 3, 3.88, "2022-09-12"),
    ("STU-2025-0004", "Karim", "Boudiaf", "karim.boudiaf@univ-annaba.dz", "2002-07-09", "male", "Mathematics", 4, 2.74, "2021-09-15"),
    ("STU-2025-0005", "Lina", "Hamdi", "lina.hamdi@univ-annaba.dz", "2004-01-30", "female", "Mathematics", 2, 3.41, "2023-09-11"),
    ("STU-2025-0006", "Rayan", "Zerrouki", "rayan.zerrouki@univ-annaba.dz", "2003-05-12", "male", "Physics", 3, 2.95, "2022-09-12"),
    ("STU-2025-0007", "Nour", "Bensalem", "nour.bensalem@univ-annaba.dz", "2004-09-25", "female", "Physics", 2, 3.70, "2023-09-11"),
    ("STU-2025-0008", "Anis", "Ferhat", "anis.ferhat@univ-annaba.dz", "2002-12-01", "male", "Electrical Engineering", 4, 3.05, "2021-09-15"),
    ("STU-2025-0009", "Meriem", "Cherif", "meriem.cherif@univ-annaba.dz", "2005-03-18", "female", "Chemistry", 1, None, "2025-09-14"),
    ("STU-2025-0010", "Walid", "Saadi", "walid.saadi@univ-annaba.dz", "2003-10-07", "male", "Biology", 3, 3.28, "2022-09-12"),
]

# (course_id, name, description, department, credits, instructor, capacity, semester label)
COURSES = [
    ("CS401", "Advanced Databases", "Document stores, indexing, aggregation pipelines and cloud deployment.", "Computer Science", 6, "Dr. Karim Haddad", 40, "Fall 2025"),
    ("CS402", "Distributed Systems", "Replication, consensus and fault tolerance.", "Computer Science", 5, "Dr. Salima Rahmani", 3, "Fall 2025"),
    ("CS301", "Algorithms and Complexity", "Design and analysis of algorithms.", "Computer Science", 5, "Dr. Omar Belkacem", 35, "Spring 2026"),
    ("MA201", "Linear Algebra", "Vector spaces, matrices and eigenvalues.", "Mathematics", 4, "Dr. Nadia Meziane", 30, "Fall 2025"),
    ("PH210", "Quantum Mechanics I", "Wave functions and operators.", "Physics", 5, "Dr. Hichem Taleb", 25, "Fall 2025"),
    ("EE220", "Digital Electronics", "Logic design and microcontrollers.", "Electrical Engineering", 4, "Dr. Farid Lounis", 28, "Spring 2026"),
]

# (student_id, course_id, final status, grade)
ENROLLMENTS = [
    ("STU-2025-0001", "CS401", "enrolled", None),
    ("STU-2025-0002", "CS401", "enrolled", None),
    ("STU-2025-0003", "CS401", "enrolled", None),
    ("STU-2025-0001", "CS402", "enrolled", None),
    ("STU-2025-0002", "CS402", "enrolled", None),
    ("STU-2025-0003", "CS402", "enrolled", None),   # fills CS402 (capacity 3)
    ("STU-2025-0004", "MA201", "enrolled", None),
    ("STU-2025-0005", "MA201", "enrolled", None),
    ("STU-2025-0006", "PH210", "enrolled", None),
    ("STU-2025-0007", "PH210", "dropped", None),
    ("STU-2025-0008", "EE220", "enrolled", None),
    ("STU-2025-0001", "CS301", "completed", 16.5),
    ("STU-2025-0002", "CS301", "failed", 7.0),
]


def main() -> int:
    try:
        settings = get_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    db = database.get_db(settings)
    created = skipped = 0
    try:
        database.ping(db)
        print(f"Inserting sample data into '{settings.database_name}' ...")
        for sid, first, last, email, dob, gender, dept, year, gpa, since in STUDENTS:
            if db.students.find_one({"$or": [{"student_id": sid}, {"email": email}]}, {"_id": 1}):
                skipped += 1
                continue
            student_service.create_student(db, {
                "student_id": sid, "first_name": first, "last_name": last, "email": email,
                "date_of_birth": dob, "gender": gender, "department": dept, "academic_year": year,
                "gpa": gpa, "enrollment_date": since, "is_active": True})
            created += 1
        for cid, name, desc, dept, credits, teacher, cap, sem in COURSES:
            if db.courses.find_one({"course_id": cid}, {"_id": 1}):
                skipped += 1
                continue
            course_service.create_course(db, {
                "course_id": cid, "name": name, "description": desc, "department": dept,
                "credits": credits, "instructor": teacher, "max_capacity": cap, "semester": sem})
            created += 1
        for sid, cid, status, grade in ENROLLMENTS:
            student = db.students.find_one({"student_id": sid}, {"_id": 1})
            course = db.courses.find_one({"course_id": cid}, {"_id": 1})
            if student and course and db.enrollments.find_one(
                    {"student_ref": student["_id"], "course_ref": course["_id"]}, {"_id": 1}):
                skipped += 1
                continue
            try:
                row = enrollment_service.create_enrollment(db, {"student_id": sid, "course_id": cid})
                if status != "enrolled":
                    payload = {"status": status}
                    if grade is not None:
                        payload["grade"] = grade
                    enrollment_service.update_enrollment(db, row["enrollment_id"], payload)
                created += 1
            except ApiError as exc:
                print(f"  skipped enrollment {sid} -> {cid}: {exc.message}")
                skipped += 1
        print(f"Done: {created} record(s) created, {skipped} skipped (already present).")
        print(f"Totals: {db.students.count_documents({})} students, {db.courses.count_documents({})} courses, "
              f"{db.enrollments.count_documents({})} enrollments.")
        return 0
    except PyMongoError as exc:
        print(f"Database error: {type(exc).__name__}. Run setup_database.py first and check .env.", file=sys.stderr)
        return 3
    finally:
        database.close_client()


if __name__ == "__main__":
    sys.exit(main())
