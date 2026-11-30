"""
Database schema, connection management, queries, and demo seeding for BlindGrade AZ.
Using SQLite with foreign key enforcement and JSON field serialization.
"""
import json
import sqlite3
import os
from typing import Optional, List, Dict, Any
from pathlib import Path

from config import DB_PATH, UPLOAD_DIR
from auth import hash_password
from anonymizer import generate_anonymous_code, compute_fairness_analytics


def get_db_connection() -> sqlite3.Connection:
    """Open a database connection with dictionary-like row factory and FK enabled."""
    conn = sqlite3.connect(str(DB_PATH), timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Create all required tables if they do not exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('tutor', 'teacher', 'student')),
        department TEXT DEFAULT 'Kompüter Elmləri və Mühəndisliyi',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL,
        title TEXT NOT NULL,
        semester TEXT NOT NULL,
        tutor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        exam_type TEXT NOT NULL CHECK(exam_type IN ('Midterm', 'Final')),
        max_score REAL DEFAULT 100.0,
        rubric_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'assigned_to_teacher', 'grading_in_progress', 'graded', 'revealed_and_distributed')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS exam_submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        anonymous_code TEXT NOT NULL UNIQUE,
        file_name TEXT NOT NULL,
        file_path TEXT NOT NULL,
        file_type TEXT NOT NULL DEFAULT 'pdf',
        content_preview TEXT,
        submission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(exam_id, student_id)
    );

    CREATE TABLE IF NOT EXISTS evaluations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        submission_id INTEGER NOT NULL UNIQUE REFERENCES exam_submissions(id) ON DELETE CASCADE,
        teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        criteria_scores_json TEXT NOT NULL,
        total_score REAL NOT NULL,
        feedback TEXT,
        graded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS student_impressions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        activity_tag TEXT NOT NULL DEFAULT 'Orta fəallıq',
        prior_impression_score REAL NOT NULL DEFAULT 65.0,
        notes TEXT,
        UNIQUE(course_id, student_id)
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT 'system',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()
    conn.close()


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    """Convert an sqlite3.Row object into a standard Python dict."""
    if row is None:
        return None
    return dict(row)


def rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    """Convert a list of sqlite3.Row objects to standard Python dicts."""
    return [dict(r) for r in rows]


# ---------------- USER OPERATIONS ----------------

def create_user(email: str, password_raw: str, full_name: str, role: str, department: str = "Kompüter Elmləri") -> int:
    """Create a new user with safely hashed password."""
    conn = get_db_connection()
    cursor = conn.cursor()
    pwd_hash = hash_password(password_raw)
    cursor.execute(
        "INSERT INTO users (email, password_hash, full_name, role, department) VALUES (?, ?, ?, ?, ?)",
        (email.strip().lower(), pwd_hash, full_name.strip(), role, department)
    )
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Fetch user by email address."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Fetch user by primary key ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, full_name, role, department, created_at FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def list_users_by_role(role: str) -> List[Dict[str, Any]]:
    """List all users having a specified role."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, full_name, role, department FROM users WHERE role = ? ORDER BY full_name", (role,))
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


# ---------------- COURSE & EXAM OPERATIONS ----------------

def create_course(code: str, title: str, semester: str, tutor_id: int, teacher_id: int) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO courses (code, title, semester, tutor_id, teacher_id) VALUES (?, ?, ?, ?, ?)",
        (code.strip().upper(), title.strip(), semester.strip(), tutor_id, teacher_id)
    )
    cid = cursor.lastrowid
    conn.commit()
    conn.close()
    return cid


def list_courses(user_id: Optional[int] = None, role: Optional[str] = None) -> List[Dict[str, Any]]:
    """List courses filtered by role and user ID if applicable."""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT c.*,
               tu.full_name as tutor_name, tu.email as tutor_email,
               te.full_name as teacher_name, te.email as teacher_email,
               (SELECT COUNT(*) FROM exams WHERE course_id = c.id) as exam_count
        FROM courses c
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
    """
    params = []
    if role == "tutor" and user_id:
        query += " WHERE c.tutor_id = ?"
        params.append(user_id)
    elif role == "teacher" and user_id:
        query += " WHERE c.teacher_id = ?"
        params.append(user_id)
    query += " ORDER BY c.code"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


def get_course_by_id(course_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.*,
               tu.full_name as tutor_name, tu.email as tutor_email,
               te.full_name as teacher_name, te.email as teacher_email
        FROM courses c
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        WHERE c.id = ?
    """, (course_id,))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def create_exam(course_id: int, title: str, exam_type: str, max_score: float, rubric: List[Dict[str, Any]]) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    rubric_str = json.dumps(rubric, ensure_ascii=False)
    cursor.execute(
        "INSERT INTO exams (course_id, title, exam_type, max_score, rubric_json, status) VALUES (?, ?, ?, ?, ?, 'draft')",
        (course_id, title.strip(), exam_type, max_score, rubric_str)
    )
    eid = cursor.lastrowid
    conn.commit()
    conn.close()
    return eid


def get_exam_by_id(exam_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT e.*, c.code as course_code, c.title as course_title, c.semester,
               c.tutor_id, c.teacher_id,
               tu.full_name as tutor_name,
               te.full_name as teacher_name
        FROM exams e
        JOIN courses c ON e.course_id = c.id
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        WHERE e.id = ?
    """, (exam_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    d["rubric"] = json.loads(d.get("rubric_json") or "[]")
    return d


def list_exams(course_id: Optional[int] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    query = """
        SELECT e.*, c.code as course_code, c.title as course_title,
               c.tutor_id, c.teacher_id,
               (SELECT COUNT(*) FROM exam_submissions WHERE exam_id = e.id) as submission_count,
               (SELECT COUNT(*) FROM exam_submissions s JOIN evaluations ev ON s.id = ev.submission_id WHERE s.exam_id = e.id) as graded_count
        FROM exams e
        JOIN courses c ON e.course_id = c.id
    """
    params = []
    if course_id:
        query += " WHERE e.course_id = ?"
        params.append(course_id)
    query += " ORDER BY e.id DESC"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["rubric"] = json.loads(d.get("rubric_json") or "[]")
        result.append(d)
    return result


def update_exam_status(exam_id: int, new_status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE exams SET status = ? WHERE id = ?", (new_status, exam_id))
    conn.commit()
    conn.close()


# ---------------- SUBMISSION & ANONYMOUS MAPPING ----------------

def create_submission(
    exam_id: int,
    student_id: int,
    file_name: str,
    file_path: str,
    file_type: str = "pdf",
    content_preview: str = ""
) -> Dict[str, Any]:
    """Create exam submission with generated anonymous code."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get existing codes to avoid collision
    cursor.execute("SELECT anonymous_code FROM exam_submissions WHERE exam_id = ?", (exam_id,))
    existing_codes = {r["anonymous_code"] for r in cursor.fetchall()}
    anon_code = generate_anonymous_code(existing_codes)

    cursor.execute("""
        INSERT INTO exam_submissions (exam_id, student_id, anonymous_code, file_name, file_path, file_type, content_preview)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (exam_id, student_id, anon_code, file_name, file_path, file_type, content_preview))

    sub_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "id": sub_id,
        "exam_id": exam_id,
        "student_id": student_id,
        "anonymous_code": anon_code,
        "file_name": file_name,
        "file_path": file_path
    }


def list_submissions_for_tutor(exam_id: int) -> List[Dict[str, Any]]:
    """Tutor view: sees both student real identity and anonymous code."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*, u.full_name as student_name, u.email as student_email,
               ev.total_score, ev.feedback, ev.criteria_scores_json, ev.graded_at,
               imp.activity_tag, imp.prior_impression_score
        FROM exam_submissions s
        JOIN users u ON s.student_id = u.id
        LEFT JOIN evaluations ev ON s.id = ev.submission_id
        LEFT JOIN exams e ON s.exam_id = e.id
        LEFT JOIN student_impressions imp ON (imp.course_id = e.course_id AND imp.student_id = s.student_id)
        WHERE s.exam_id = ?
        ORDER BY s.id ASC
    """, (exam_id,))
    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        d = dict(r)
        if d.get("criteria_scores_json"):
            d["criteria_scores"] = json.loads(d["criteria_scores_json"])
        else:
            d["criteria_scores"] = []
        result.append(d)
    return result


def list_submissions_for_teacher(teacher_id: int, exam_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Teacher view: STRICTLY ANONYMOUS.
    Contains NO student_name, student_email, or student_id.
    Only anonymous_code, submission_id, file, exam title, and rubric.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT s.id as submission_id, s.exam_id, s.anonymous_code,
               s.file_name, s.file_path, s.file_type, s.content_preview, s.submission_date,
               e.title as exam_title, e.exam_type, e.max_score, e.rubric_json, e.status as exam_status,
               c.code as course_code, c.title as course_title,
               ev.id as evaluation_id, ev.total_score, ev.feedback, ev.criteria_scores_json, ev.graded_at
        FROM exam_submissions s
        JOIN exams e ON s.exam_id = e.id
        JOIN courses c ON e.course_id = c.id
        LEFT JOIN evaluations ev ON s.id = ev.submission_id
        WHERE c.teacher_id = ? AND e.status IN ('assigned_to_teacher', 'grading_in_progress', 'graded', 'revealed_and_distributed')
    """
    params = [teacher_id]
    if exam_id:
        query += " AND e.id = ?"
        params.append(exam_id)
    query += " ORDER BY s.anonymous_code ASC"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        d = dict(r)
        d["rubric"] = json.loads(d.get("rubric_json") or "[]")
        if d.get("criteria_scores_json"):
            d["criteria_scores"] = json.loads(d["criteria_scores_json"])
        else:
            d["criteria_scores"] = []
        # Double check: ensure no student details leak into the returned dict
        for forbidden in ["student_name", "student_email", "student_id"]:
            d.pop(forbidden, None)
        result.append(d)
    return result


def get_single_anonymous_submission_for_teacher(teacher_id: int, submission_id: int) -> Optional[Dict[str, Any]]:
    """Fetch single submission anonymously for grading."""
    items = list_submissions_for_teacher(teacher_id)
    for it in items:
        if it["submission_id"] == submission_id:
            return it
    return None


# ---------------- EVALUATION (RUBRIC GRADING) ----------------

def save_or_update_evaluation(
    submission_id: int,
    teacher_id: int,
    criteria_scores: List[Dict[str, Any]],
    feedback: str
) -> Dict[str, Any]:
    """Save or update anonymous rubric evaluation."""
    total_score = sum(float(c.get("points", 0)) for c in criteria_scores)
    criteria_json = json.dumps(criteria_scores, ensure_ascii=False)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO evaluations (submission_id, teacher_id, criteria_scores_json, total_score, feedback, graded_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(submission_id) DO UPDATE SET
            teacher_id = excluded.teacher_id,
            criteria_scores_json = excluded.criteria_scores_json,
            total_score = excluded.total_score,
            feedback = excluded.feedback,
            graded_at = CURRENT_TIMESTAMP
    """, (submission_id, teacher_id, criteria_json, total_score, feedback))

    # Check if all submissions of this exam are graded
    cursor.execute("""
        SELECT e.id,
               (SELECT COUNT(*) FROM exam_submissions WHERE exam_id = e.id) as total_subs,
               (SELECT COUNT(*) FROM exam_submissions s2 JOIN evaluations ev ON s2.id = ev.submission_id WHERE s2.exam_id = e.id) as graded_subs
        FROM exams e
        JOIN exam_submissions s ON s.exam_id = e.id
        WHERE s.id = ?
    """, (submission_id,))
    exam_stat = cursor.fetchone()

    if exam_stat:
        exam_id = exam_stat["id"]
        total = exam_stat["total_subs"]
        graded = exam_stat["graded_subs"]
        if total > 0 and graded >= total:
            cursor.execute("UPDATE exams SET status = 'graded' WHERE id = ? AND status != 'revealed_and_distributed'", (exam_id,))
        else:
            cursor.execute("UPDATE exams SET status = 'grading_in_progress' WHERE id = ? AND status = 'assigned_to_teacher'", (exam_id,))

    conn.commit()
    conn.close()

    return {
        "submission_id": submission_id,
        "total_score": total_score,
        "feedback": feedback,
        "criteria_scores": criteria_scores
    }


# ---------------- REVEAL & GRADE DISTRIBUTION ----------------

def reveal_and_distribute_exam_grades(exam_id: int, tutor_id: int) -> Dict[str, Any]:
    """
    Tutor triggers post-reveal distribution:
    1. Locks exam status to 'revealed_and_distributed'
    2. Sends personal notifications to all enrolled students with their Midterm / Final grade
    3. Computes Fairness & Bias analytics
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # Verify tutor manages this exam
    cursor.execute("""
        SELECT e.*, c.code as course_code, c.title as course_title, c.tutor_id
        FROM exams e
        JOIN courses c ON e.course_id = c.id
        WHERE e.id = ?
    """, (exam_id,))
    exam = cursor.fetchone()
    if not exam:
        conn.close()
        raise ValueError("İmtahan tapılmadı.")
    if exam["tutor_id"] != tutor_id:
        conn.close()
        raise PermissionError("Siz bu imtahanın təyin olunmuş tyutoru deyilsiniz.")

    # Update exam status
    cursor.execute("UPDATE exams SET status = 'revealed_and_distributed' WHERE id = ?", (exam_id,))

    # Retrieve all graded student submissions
    cursor.execute("""
        SELECT s.student_id, s.anonymous_code, ev.total_score, u.full_name as student_name
        FROM exam_submissions s
        JOIN evaluations ev ON s.id = ev.submission_id
        JOIN users u ON s.student_id = u.id
        WHERE s.exam_id = ?
    """, (exam_id,))
    graded_subs = cursor.fetchall()

    notif_count = 0
    for sub in graded_subs:
        stu_id = sub["student_id"]
        score = sub["total_score"]
        title_az = f"Yeni İmtahan Nəticəsi: {exam['course_code']} ({exam['exam_type']})"
        msg_az = (
            f"Hörmətli {sub['student_name']}, {exam['course_title']} fənni üzrə {exam['exam_type']} "
            f"anonim imtahan nəticəniz açıqlandı. Topladığınız yekun bal: {score:.1f} / {exam['max_score']:.0f}. "
            f"Ətraflı rubrik qiymətləndirməsini şəxsi kabinetinizdə nəzərdən keçirə bilərsiniz."
        )
        cursor.execute("""
            INSERT INTO notifications (user_id, title, message, type)
            VALUES (?, ?, ?, 'grade_revealed')
        """, (stu_id, title_az, msg_az))
        notif_count += 1

    conn.commit()
    conn.close()

    # Compute fairness analytics
    fairness = get_exam_fairness_analytics(exam_id)

    return {
        "exam_id": exam_id,
        "exam_title": exam["title"],
        "exam_type": exam["exam_type"],
        "status": "revealed_and_distributed",
        "distributed_students_count": notif_count,
        "fairness_analytics": fairness
    }


def get_exam_fairness_analytics(exam_id: int) -> Dict[str, Any]:
    """Retrieve submissions with prior impressions and calculate fairness metrics."""
    submissions = list_submissions_for_tutor(exam_id)
    return compute_fairness_analytics(submissions)


# ---------------- STUDENT PERSONAL CABINET ----------------

def get_student_grades_and_courses(student_id: int) -> Dict[str, Any]:
    """
    Student view:
    Returns ONLY the requesting student's courses, Midterm and Final exam grades,
    detailed rubric criteria breakdown, and feedback.
    Never returns other students' data or anonymous codes.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.id as course_id, c.code as course_code, c.title as course_title, c.semester,
               tu.full_name as tutor_name, te.full_name as teacher_name,
               e.id as exam_id, e.title as exam_title, e.exam_type, e.max_score, e.status as exam_status,
               s.id as submission_id, s.file_name, s.submission_date,
               ev.total_score, ev.feedback, ev.criteria_scores_json, ev.graded_at
        FROM exam_submissions s
        JOIN exams e ON s.exam_id = e.id
        JOIN courses c ON e.course_id = c.id
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        LEFT JOIN evaluations ev ON s.id = ev.submission_id
        WHERE s.student_id = ?
        ORDER BY c.code, e.exam_type DESC
    """, (student_id,))
    rows = cursor.fetchall()
    conn.close()

    courses_map = {}
    total_gpa_score = 0.0
    graded_count = 0

    for r in rows:
        cid = r["course_id"]
        if cid not in courses_map:
            courses_map[cid] = {
                "course_id": cid,
                "course_code": r["course_code"],
                "course_title": r["course_title"],
                "semester": r["semester"],
                "tutor_name": r["tutor_name"],
                "teacher_name": r["teacher_name"],
                "midterm": None,
                "final": None,
            }

        exam_type = r["exam_type"]
        is_revealed = (r["exam_status"] == "revealed_and_distributed")

        exam_data = {
            "exam_id": r["exam_id"],
            "exam_title": r["exam_title"],
            "exam_type": exam_type,
            "max_score": r["max_score"],
            "status": r["exam_status"],
            "status_label_az": "Nəticə Açıqlandı" if is_revealed else (
                "Yoxlanılır" if r["total_score"] is not None else "Təhvil verilib (Yoxlama gözləyir)"
            ),
            "is_revealed": is_revealed,
            "file_name": r["file_name"],
            "submission_date": r["submission_date"],
            # Strict isolation: score and feedback only shown when revealed
            "total_score": r["total_score"] if is_revealed else None,
            "feedback": r["feedback"] if is_revealed else None,
            "criteria_scores": json.loads(r["criteria_scores_json"]) if (is_revealed and r["criteria_scores_json"]) else None,
            "graded_at": r["graded_at"] if is_revealed else None,
        }

        if is_revealed and r["total_score"] is not None:
            total_gpa_score += float(r["total_score"])
            graded_count += 1

        if exam_type == "Midterm":
            courses_map[cid]["midterm"] = exam_data
        elif exam_type == "Final":
            courses_map[cid]["final"] = exam_data

    avg_score = round(total_gpa_score / graded_count, 1) if graded_count > 0 else 0.0

    return {
        "student_id": student_id,
        "courses": list(courses_map.values()),
        "summary": {
            "enrolled_courses_count": len(courses_map),
            "graded_exams_count": graded_count,
            "average_revealed_score": avg_score
        }
    }


# ---------------- NOTIFICATIONS ----------------

def create_notification(user_id: int, title: str, message: str, type_str: str = "system") -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO notifications (user_id, title, message, type) VALUES (?, ?, ?, ?)",
        (user_id, title, message, type_str)
    )
    nid = cursor.lastrowid
    conn.commit()
    conn.close()
    return nid


def get_user_notifications(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM notifications
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
    """, (user_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


def mark_notification_as_read(notification_id: int, user_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?", (notification_id, user_id))
    conn.commit()
    conn.close()


def mark_all_notifications_read(user_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


# ---------------- SEEDING INITIAL DATA ----------------

def seed_impression(course_id: int, student_id: int, activity_tag: str, prior_impression: float, notes: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO student_impressions (course_id, student_id, activity_tag, prior_impression_score, notes)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(course_id, student_id) DO UPDATE SET
            activity_tag = excluded.activity_tag,
            prior_impression_score = excluded.prior_impression_score,
            notes = excluded.notes
    """, (course_id, student_id, activity_tag, prior_impression, notes))
    conn.commit()
    conn.close()


def seed_initial_data():
    """Seed comprehensive initial demo data for university roles."""
    init_db()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as cnt FROM users")
    if cursor.fetchone()["cnt"] > 0:
        conn.close()
        return  # already seeded
    conn.close()

    # 1. Create Demo Users
    # Tyutor
    tutor_id = create_user(
        email="tyutor@univer.edu.az",
        password_raw="tyutor123*",
        full_name="Leyla Məmmədova",
        role="tutor",
        department="Tədris və İmtahan Şöbəsi"
    )

    # Müəllim
    teacher_id = create_user(
        email="muellim@univer.edu.az",
        password_raw="muellim123*",
        full_name="Prof. Dr. Rəşad Əliyev",
        role="teacher",
        department="Kompüter Mühəndisliyi Kafedrası"
    )

    # Tələbələr
    s1_id = create_user(
        email="ku312313@univer.edu.az",
        password_raw="elekber123499*",
        full_name="Ələkbər Sadıqov",
        role="student",
        department="İnformasiya Texnologiyaları"
    )

    s2_id = create_user(
        email="aytac.h@univer.edu.az",
        password_raw="telebe123*",
        full_name="Aytac Həsənova",
        role="student",
        department="İnformasiya Texnologiyaları"
    )

    s3_id = create_user(
        email="kamran.v@univer.edu.az",
        password_raw="telebe123*",
        full_name="Kamran Vəliyev",
        role="student",
        department="Kompüter Elmləri"
    )

    s4_id = create_user(
        email="nigar.q@univer.edu.az",
        password_raw="telebe123*",
        full_name="Nigar Qasımova",
        role="student",
        department="Kompüter Elmləri"
    )

    # 2. Create Courses
    c1_id = create_course(
        code="CS201",
        title="Alqoritmlər və Məlumat Strukturları",
        semester="2026 Payız",
        tutor_id=tutor_id,
        teacher_id=teacher_id
    )

    c2_id = create_course(
        code="CS304",
        title="Verilənlər Bazasının İdarəedilməsi Sistemləri",
        semester="2026 Payız",
        tutor_id=tutor_id,
        teacher_id=teacher_id
    )

    # 3. Create Rubrics and Exams
    rubric_cs201 = [
        {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "description": "Tələbənin təklif etdiyi alqoritmin riyazi və struktur tamlığı"},
        {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "description": "Təmiz arxitektura, dəyişənlərin adlandırılması və modulluq"},
        {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "description": "Vaxt və yaddaş sərfiyyatının düzgün analizi"}
    ]

    rubric_cs304 = [
        {"name": "Relasiya Sxemi və Normallaşdırma (3NF/BCNF)", "max_points": 35, "description": "Cədvəllər arası əlaqələr və anomalilərin qarşısının alınması"},
        {"name": "Kompleks SQL / İndeksləmə Taktikası", "max_points": 35, "description": "JOIN əməliyyatları, aqreqasiyalar və indeks optimizasiyası"},
        {"name": "ACID Xassələri və Tranzaksiya İdarəetməsi", "max_points": 30, "description": "İzolyasiya səviyyələri və kilidləmə mexanizmləri"}
    ]

    # CS201 Midterm (already graded & revealed to students)
    e1_midterm = create_exam(
        course_id=c1_id,
        title="CS201 Aralıq İmtahanı (Midterm)",
        exam_type="Midterm",
        max_score=100.0,
        rubric=rubric_cs201
    )

    # CS201 Final (submitted, currently assigned to teacher for blind grading)
    e1_final = create_exam(
        course_id=c1_id,
        title="CS201 Yekun İmtahanı (Final)",
        exam_type="Final",
        max_score=100.0,
        rubric=rubric_cs201
    )
    update_exam_status(e1_final, "assigned_to_teacher")

    # CS304 Midterm (graded by teacher, waiting for tutor to reveal and distribute)
    e2_midterm = create_exam(
        course_id=c2_id,
        title="CS304 Aralıq İmtahanı (Midterm)",
        exam_type="Midterm",
        max_score=100.0,
        rubric=rubric_cs304
    )
    update_exam_status(e2_midterm, "graded")

    # 4. Generate mock physical exam files
    mock_files = {}
    samples_dir = UPLOAD_DIR / "samples"
    os.makedirs(samples_dir, exist_ok=True)

    def write_sample_exam_file(filename: str, content: str) -> str:
        filepath = samples_dir / filename
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return str(filepath)

    f1 = write_sample_exam_file(
        "CS201_Midterm_Paper_S1.pdf",
        "=== BAKI DÖVLƏT UNİVERSİTETİ / İMTAHAN VƏRƏQİ ===\n"
        "Fənn: CS201 Alqoritmlər və Məlumat Strukturları\n"
        "Sual 1: Qırmızı-Qara Ağaclar (Red-Black Trees) balansı və rotasiya addımları.\n"
        "Həll: Sol və sağ rotasiyalar ətraflı qrafiklərlə təsvir edilib. Vaxt mürəkkəbliyi O(log n).\n"
        "Sual 2: Dynamic Programming - Ən uzun artan ardıcıllıq (LIS).\n"
        "Həll: O(n log n) binar axtarış optimizasiyası ilə yazılmışdır."
    )
    f2 = write_sample_exam_file(
        "CS201_Midterm_Paper_S2.pdf",
        "=== İMTAHAN VƏRƏQİ ===\n"
        "Fənn: CS201 Alqoritmlər\n"
        "Sual 1: Ağac rotasiyaları qismən düzgün izah olunub.\n"
        "Sual 2: Dinamik proqramlaşdırma həlli O(n^2) mürəkkəblikdə işlənib."
    )
    f3 = write_sample_exam_file(
        "CS201_Midterm_Paper_S3.pdf",
        "=== İMTAHAN VƏRƏQİ ===\n"
        "Fənn: CS201 Alqoritmlər\n"
        "Sual 1: Rotasiya qaydaları dəqiqdir.\n"
        "Sual 2: Dinamik proqramlaşdırma matris həlli yazılıb."
    )
    f4 = write_sample_exam_file(
        "CS201_Midterm_Paper_S4.pdf",
        "=== İMTAHAN VƏRƏQİ ===\n"
        "Fənn: CS201 Alqoritmlər\n"
        "Sual 1: Binar axtarış ağacı balanslaşdırma izahatı.\n"
        "Sual 2: Rekursiv həll və memoization nümunəsi."
    )

    # 5. Seed Prior Impressions (for Fairness & Bias Analytics)
    # Ələkbər Sadıqov (Quiet student, high technical skill): prior impression low (62) because he doesn't speak much
    seed_impression(c1_id, s1_id, "Sakit / Az iştirak edən", 62.0, "Dərslərdə çox sakitdir, suallara nadir hallarda cavab verir.")
    # Aytac Həsənova (Quiet student): prior impression 68
    seed_impression(c1_id, s2_id, "Sakit / Az iştirak edən", 68.0, "Sakit tələbədir, lakin tapşırıqları vaxtında verir.")
    # Kamran Vəliyev (Outspoken student, active speaker in class): prior impression high (90)
    seed_impression(c1_id, s3_id, "Fəal / Çox danışan", 90.0, "Dərs boyu fəaldır, daim müzakirələrdə öndədir.")
    # Nigar Qasımova (Medium activity): prior impression 75
    seed_impression(c1_id, s4_id, "Orta fəallıq", 75.0, "Orta dərəcədə fəallıq göstərir.")

    # 6. Create Submissions for CS201 Midterm
    sub1 = create_submission(e1_midterm, s1_id, "CS201_Midterm_Paper_S1.pdf", f1, "pdf", "Red-Black Tree rotasiyaları və LIS O(n log n) həlli")
    sub2 = create_submission(e1_midterm, s2_id, "CS201_Midterm_Paper_S2.pdf", f2, "pdf", "Ağac rotasiyaları və O(n^2) DP həlli")
    sub3 = create_submission(e1_midterm, s3_id, "CS201_Midterm_Paper_S3.pdf", f3, "pdf", "Dinamik proqramlaşdırma matris həlli")
    sub4 = create_submission(e1_midterm, s4_id, "CS201_Midterm_Paper_S4.pdf", f4, "pdf", "Rekursiv həll və memoization nümunəsi")

    # 7. Teacher Grades CS201 Midterm under ANONYMOUS rubric:
    # Notice: Ələkbər (sub1) gets 95.0 because the code and algorithm logic was brilliant!
    # Kamran (sub3) gets 74.0 because the theoretical proof was lacking, despite his outspoken persona!
    save_or_update_evaluation(
        sub1["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 39, "comment": "Mükəmməl riyazi isbat və rotasiya alqoritmi"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 28, "comment": "Təmiz arxitektura"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 28, "comment": "O(n log n) optimal yanaşma"}
        ],
        "Əla iş! Anonim vərəqdəki həll alqoritmik cəhətdən ən yüksək səviyyədə işlənmişdir."
    )

    save_or_update_evaluation(
        sub2["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 32, "comment": "Düzgündür, lakin kənar hallar nəzərə alınmayıb"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 24, "comment": "Struktur aydındır"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 22, "comment": "O(n^2) daha da optimallaşdırıla bilərdi"}
        ],
        "Yaxşı nəticə, lakin mürəkkəblik analizində xırda səhvlər var."
    )

    save_or_update_evaluation(
        sub3["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 28, "comment": "Bəzi addımlar buraxılıb"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 24, "comment": "Normal"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 22, "comment": "Analiz tam deyil"}
        ],
        "Praktik həll var, amma alqoritm isbatı zəifdir."
    )

    save_or_update_evaluation(
        sub4["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 34, "comment": "Kifayət qədər yaxşı məntiq"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 26, "comment": "Yaxşı üslub"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 25, "comment": "Düzgün hesablanıb"}
        ],
        "Gözəl həll və səliqəli yazı."
    )

    # 8. Reveal and Distribute CS201 Midterm grades!
    reveal_and_distribute_exam_grades(e1_midterm, tutor_id)

    # 9. Create Submissions for CS201 Final (Waiting for teacher to grade)
    f_final_1 = write_sample_exam_file("CS201_Final_Paper_S1.pdf", "CS201 Yekun İmtahan İşi - Qraf alqoritmləri, Dijkstra və A* həlləri")
    f_final_2 = write_sample_exam_file("CS201_Final_Paper_S2.pdf", "CS201 Yekun İmtahan İşi - Prim və Kruskal MST alqoritmləri")
    f_final_3 = write_sample_exam_file("CS201_Final_Paper_S3.pdf", "CS201 Yekun İmtahan İşi - Şəbəkə axınları (Ford-Fulkerson)")
    create_submission(e1_final, s1_id, "CS201_Final_Paper_S1.pdf", f_final_1, "pdf", "Dijkstra və A* optimal yol axtarışı")
    create_submission(e1_final, s2_id, "CS201_Final_Paper_S2.pdf", f_final_2, "pdf", "Prim və Kruskal MST tətbiqi")
    create_submission(e1_final, s3_id, "CS201_Final_Paper_S3.pdf", f_final_3, "pdf", "Ford-Fulkerson şəbəkə axını")

    # 10. Create Submissions for CS304 Midterm (Teacher already evaluated, waiting for tutor reveal)
    f_db_1 = write_sample_exam_file("CS304_Midterm_Paper_S1.pdf", "CS304 Aralıq İmtahan İşi - BCNF dekompozisiyası və İndeks skanları")
    sub_db1 = create_submission(e2_midterm, s1_id, "CS304_Midterm_Paper_S1.pdf", f_db_1, "pdf", "BCNF normallaşdırması və B-Tree indeks analizi")
    save_or_update_evaluation(
        sub_db1["id"], teacher_id,
        [
            {"name": "Relasiya Sxemi və Normallaşdırma (3NF/BCNF)", "max_points": 35, "points": 34, "comment": "Dekompozisiya mükəmməldir"},
            {"name": "Kompleks SQL / İndeksləmə Taktikası", "max_points": 35, "points": 33, "comment": "İndeks seçimi düzgündür"},
            {"name": "ACID Xassələri və Tranzaksiya İdarəetməsi", "max_points": 30, "points": 28, "comment": "İzolyasiya səviyyələri dəqiqdir"}
        ],
        "Verilənlər bazası arxitekturası üzrə nümunəvi imtahan işi."
    )
    seed_impression(c2_id, s1_id, "Sakit / Az iştirak edən", 65.0, "Dərsdə sakitdir.")

    # Send initial welcoming notifications
    create_notification(
        tutor_id,
        "Sistemə Xoş Gəlmisiniz",
        "BlindGrade AZ Portalına xoş gəlmisiniz. Tyutor səlahiyyətləri ilə imtahan vərəqlərini anonimləşdirə və nəticələri tələbələrə çatdıra bilərsiniz.",
        "system"
    )
    create_notification(
        teacher_id,
        "Yeni Anonim Yoxlama Növbəsi",
        "CS201 Final imtahanı üzrə anonim vərəqlər yoxlama növbənizə daxil edildi. Tələbə adları qapalı saxlanılır.",
        "assignment"
    )
