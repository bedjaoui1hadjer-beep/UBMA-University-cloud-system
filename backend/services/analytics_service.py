"""Business logic for analytics: MongoDB aggregation pipelines Q1-Q10, M1, M2 (design section 8)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..utils.exceptions import ValidationError
from ..utils.identifiers import STUDENT_ID_RE, lookup_filter
from ..utils.serializers import serialize
from ..utils.terms import term_label
from .course_service import term_filter


def _labelled(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for r in rows:
        if "semester" in r and "academic_year" in r:
            r["label"] = term_label(r["semester"], r["academic_year"])
    return rows


def _run(coll, pipeline) -> List[Dict[str, Any]]:
    return serialize(list(coll.aggregate(pipeline)))


# Q1 / Q2 ------------------------------------------------------------------------------------
def students_of_department(db, department: str) -> list:
    rows = db.students.find(
        {"department": department, "is_active": True},
        {"_id": 0, "student_id": 1, "first_name": 1, "last_name": 1, "email": 1, "academic_year": 1, "gpa": 1},
    ).sort([("last_name", 1), ("first_name", 1)])
    return serialize(list(rows))


def students_above_gpa(db, threshold: float) -> list:
    rows = db.students.find(
        {"gpa": {"$gte": threshold}},
        {"_id": 0, "student_id": 1, "first_name": 1, "last_name": 1, "department": 1, "gpa": 1},
    ).sort("gpa", -1)
    return serialize(list(rows))


# Q3 / Q4 ------------------------------------------------------------------------------------
def students_per_department(db, active_only: bool = False) -> list:
    pipe: List[Dict[str, Any]] = []
    if active_only:
        pipe.append({"$match": {"is_active": True}})
    pipe += [
        {"$group": {"_id": "$department", "student_count": {"$sum": 1}}},
        {"$project": {"_id": 0, "department": "$_id", "student_count": 1}},
        {"$sort": {"student_count": -1, "department": 1}},
    ]
    return _run(db.students, pipe)


def average_gpa_per_department(db, active_only: bool = False) -> list:
    match: Dict[str, Any] = {"gpa": {"$exists": True}}
    if active_only:
        match["is_active"] = True
    return _run(db.students, [
        {"$match": match},
        {"$group": {"_id": "$department", "average_gpa": {"$avg": "$gpa"},
                    "highest_gpa": {"$max": "$gpa"}, "students_with_gpa": {"$sum": 1}}},
        {"$project": {"_id": 0, "department": "$_id", "average_gpa": {"$round": ["$average_gpa", 2]},
                      "highest_gpa": 1, "students_with_gpa": 1}},
        {"$sort": {"average_gpa": -1, "department": 1}},
    ])


def overall_average_gpa(db, active_only: bool = True) -> Optional[float]:
    match: Dict[str, Any] = {"gpa": {"$exists": True}}
    if active_only:
        match["is_active"] = True
    rows = list(db.students.aggregate([{"$match": match}, {"$group": {"_id": None, "avg": {"$avg": "$gpa"}}}]))
    return round(rows[0]["avg"], 2) if rows else None


# Q5 -----------------------------------------------------------------------------------------
def course_popularity(db, academic_year: Optional[str] = None, limit: int = 10) -> list:
    match: Dict[str, Any] = {"status": "enrolled"}
    if academic_year:
        match["academic_year"] = academic_year
    return _run(db.enrollments, [
        {"$match": match},
        {"$group": {"_id": "$course_ref", "enrollment_count": {"$sum": 1}}},
        {"$setWindowFields": {"sortBy": {"enrollment_count": -1}, "output": {"rank": {"$rank": {}}}}},
        {"$lookup": {"from": "courses", "localField": "_id", "foreignField": "_id", "as": "course"}},
        {"$unwind": "$course"},
        {"$project": {
            "_id": 0, "rank": 1, "course_id": "$course.course_id", "course_name": "$course.course_name",
            "department": "$course.department", "enrollment_count": 1,
            "maximum_capacity": "$course.maximum_capacity",
            "fill_rate_percent": {"$round": [{"$multiply": [
                {"$divide": ["$enrollment_count", "$course.maximum_capacity"]}, 100]}, 1]}}},
        {"$sort": {"rank": 1, "course_id": 1}},
        {"$limit": limit},
    ])


# Q6 -----------------------------------------------------------------------------------------
def multi_course_students(db, semester: Optional[str] = None, academic_year: Optional[str] = None) -> list:
    """Students with >= 2 active enrollments in the same term (one row per student and term)."""
    match: Dict[str, Any] = {"status": "enrolled"}
    if semester:
        match["semester"] = semester
    if academic_year:
        match["academic_year"] = academic_year
    rows = _run(db.enrollments, [
        {"$match": match},
        {"$group": {"_id": {"s": "$student_ref", "y": "$academic_year", "t": "$semester"},
                    "course_count": {"$sum": 1}, "course_refs": {"$push": "$course_ref"}}},
        {"$match": {"course_count": {"$gte": 2}}},
        {"$lookup": {"from": "students", "localField": "_id.s", "foreignField": "_id", "as": "student"}},
        {"$unwind": "$student"},
        {"$lookup": {"from": "courses", "localField": "course_refs", "foreignField": "_id", "as": "course_details"}},
        {"$project": {
            "_id": 0, "student_id": "$student.student_id",
            "full_name": {"$concat": ["$student.first_name", " ", "$student.last_name"]},
            "department": "$student.department", "academic_year": "$_id.y", "semester": "$_id.t",
            "course_count": 1, "courses": "$course_details.course_id"}},
        {"$sort": {"course_count": -1, "student_id": 1}},
    ])
    return _labelled(rows)


def multi_course_student_count(db) -> int:
    """Distinct students with >= 2 active enrollments in at least one term."""
    rows = list(db.enrollments.aggregate([
        {"$match": {"status": "enrolled"}},
        {"$group": {"_id": {"s": "$student_ref", "y": "$academic_year", "t": "$semester"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gte": 2}}},
        {"$group": {"_id": "$_id.s"}},
        {"$count": "students"},
    ]))
    return rows[0]["students"] if rows else 0


# Q7 -----------------------------------------------------------------------------------------
def enrollment_distribution(db) -> list:
    rows = _run(db.enrollments, [
        {"$group": {"_id": {"academic_year": "$academic_year", "semester": "$semester", "status": "$status"},
                    "n": {"$sum": 1}}},
        {"$group": {"_id": {"academic_year": "$_id.academic_year", "semester": "$_id.semester"},
                    "total": {"$sum": "$n"}, "by_status": {"$push": {"k": "$_id.status", "v": "$n"}}}},
        {"$project": {"_id": 0, "academic_year": "$_id.academic_year", "semester": "$_id.semester",
                      "total": 1, "by_status": {"$arrayToObject": "$by_status"}}},
        {"$setWindowFields": {"sortBy": {"academic_year": 1, "semester": 1},
                              "output": {"grand_total": {"$sum": "$total",
                                                         "window": {"documents": ["unbounded", "unbounded"]}}}}},
        {"$addFields": {"share_percent": {"$round": [
            {"$multiply": [{"$divide": ["$total", "$grand_total"]}, 100]}, 1]}}},
        {"$project": {"grand_total": 0}},
        {"$sort": {"academic_year": 1, "semester": 1}},
    ])
    return _labelled(rows)


def active_enrollments_by_term(db) -> list:
    rows = _run(db.enrollments, [
        {"$match": {"status": "enrolled"}},
        {"$group": {"_id": {"academic_year": "$academic_year", "semester": "$semester"}, "count": {"$sum": 1}}},
        {"$project": {"_id": 0, "academic_year": "$_id.academic_year", "semester": "$_id.semester", "count": 1}},
        {"$sort": {"academic_year": 1, "semester": 1}},
    ])
    return _labelled(rows)


# Q8 -----------------------------------------------------------------------------------------
def available_courses(db, semester: Optional[str] = None, academic_year: Optional[str] = None) -> list:
    match: Dict[str, Any] = {"is_active": True, "$expr": {"$lt": ["$enrolled_count", "$maximum_capacity"]}}
    if semester:
        match["semester"] = semester
    if academic_year:
        match["academic_year"] = academic_year
    rows = _run(db.courses, [
        {"$match": match},
        {"$addFields": {"available_seats": {"$subtract": ["$maximum_capacity", "$enrolled_count"]}}},
        {"$project": {"_id": 0, "course_id": 1, "course_name": 1, "instructor": 1, "semester": 1,
                      "academic_year": 1, "maximum_capacity": 1, "enrolled_count": 1, "available_seats": 1}},
        {"$sort": {"available_seats": -1, "course_id": 1}},
    ])
    return _labelled(rows)


# Q9 / Q10 -----------------------------------------------------------------------------------
def student_transcript(db, ident: str) -> list:
    flt = lookup_filter(ident, STUDENT_ID_RE, "student_id", "student")
    rows = _run(db.students, [
        {"$match": flt},
        {"$lookup": {"from": "enrollments", "localField": "_id", "foreignField": "student_ref", "as": "enrollment"}},
        {"$unwind": "$enrollment"},
        {"$lookup": {"from": "courses", "localField": "enrollment.course_ref", "foreignField": "_id", "as": "course"}},
        {"$unwind": "$course"},
        {"$project": {
            "_id": 0, "student_id": 1, "full_name": {"$concat": ["$first_name", " ", "$last_name"]},
            "academic_year": "$enrollment.academic_year", "semester": "$enrollment.semester",
            "course_id": "$course.course_id", "course_name": "$course.course_name",
            "credits": "$course.credits", "status": "$enrollment.status", "grade": "$enrollment.grade"}},
        {"$sort": {"academic_year": 1, "semester": 1, "course_id": 1}},
    ])
    return _labelled(rows)


def students_without_enrollment(db) -> list:
    return _run(db.students, [
        {"$match": {"is_active": True}},
        {"$lookup": {"from": "enrollments", "localField": "_id", "foreignField": "student_ref",
                     "pipeline": [{"$limit": 1}, {"$project": {"_id": 1}}], "as": "any_enrollment"}},
        {"$match": {"any_enrollment": {"$size": 0}}},
        {"$project": {"_id": 0, "student_id": 1, "first_name": 1, "last_name": 1,
                      "department": 1, "academic_year": 1}},
        {"$sort": {"department": 1, "last_name": 1}},
    ])


# M1 / M2 ------------------------------------------------------------------------------------
def counter_reconciliation(db) -> list:
    return _run(db.courses, [
        {"$lookup": {"from": "enrollments", "let": {"cid": "$_id"},
                     "pipeline": [{"$match": {"status": "enrolled", "$expr": {"$eq": ["$course_ref", "$$cid"]}}},
                                  {"$count": "n"}], "as": "actual"}},
        {"$addFields": {"actual_count": {"$ifNull": [{"$first": "$actual.n"}, 0]}}},
        {"$match": {"$expr": {"$ne": ["$actual_count", "$enrolled_count"]}}},
        {"$project": {"_id": 0, "course_id": 1, "enrolled_count": 1, "actual_count": 1}},
    ])


def orphan_enrollments(db) -> list:
    return _run(db.enrollments, [
        {"$lookup": {"from": "students", "localField": "student_ref", "foreignField": "_id", "as": "s"}},
        {"$lookup": {"from": "courses", "localField": "course_ref", "foreignField": "_id", "as": "c"}},
        {"$match": {"$or": [{"s": {"$size": 0}}, {"c": {"$size": 0}}]}},
        {"$project": {"_id": 0, "enrollment_id": 1,
                      "student_missing": {"$eq": [{"$size": "$s"}, 0]},
                      "course_missing": {"$eq": [{"$size": "$c"}, 0]}}},
    ])


# Dashboard bundle ---------------------------------------------------------------------------
def capacity_utilization(db) -> list:
    return _run(db.courses, [
        {"$project": {"_id": 0, "course_id": 1, "course_name": 1, "enrolled_count": 1, "maximum_capacity": 1,
                      "utilization_percent": {"$round": [{"$multiply": [
                          {"$divide": ["$enrolled_count", "$maximum_capacity"]}, 100]}, 0]}}},
        {"$sort": {"utilization_percent": -1, "course_id": 1}},
    ])


def totals(db) -> Dict[str, int]:
    return {
        "students": db.students.count_documents({}),
        "active_students": db.students.count_documents({"is_active": True}),
        "courses": db.courses.count_documents({}),
        "active_courses": db.courses.count_documents({"is_active": True}),
        "enrollments": db.enrollments.count_documents({}),
        "active_enrollments": db.enrollments.count_documents({"status": "enrolled"}),
    }


def dashboard(db) -> Dict[str, Any]:
    util = capacity_utilization(db)
    avg_util = round(sum(u["utilization_percent"] for u in util) / len(util)) if util else 0
    return {
        "totals": totals(db),
        "average_gpa": overall_average_gpa(db, active_only=True),
        "students_per_department": students_per_department(db, active_only=True),
        "average_gpa_per_department": average_gpa_per_department(db, active_only=True),
        "course_popularity": course_popularity(db, limit=6),
        "enrollment_distribution": enrollment_distribution(db),
        "active_enrollments_by_term": active_enrollments_by_term(db),
        "multi_course_students": multi_course_student_count(db),
        "capacity_utilization": util,
        "average_capacity_utilization": avg_util,
    }


def parse_term_query(query: Dict[str, str]) -> Dict[str, Optional[str]]:
    flt = term_filter(query["semester"]) if query.get("semester") else {}
    if query.get("academic_year"):
        flt["academic_year"] = query["academic_year"]
    return {"semester": flt.get("semester"), "academic_year": flt.get("academic_year")}
