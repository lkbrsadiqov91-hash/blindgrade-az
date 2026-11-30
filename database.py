"""
Database schema, connection management, queries, and demo seeding for BlindGrade AZ.
Includes student groups, mandatory first-login password change,
group course management, anonymous grading, and bias analytics.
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
    """Create all required tables and apply any schema migrations."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS student_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        faculty TEXT NOT NULL DEFAULT 'Kompüter Elmləri və İnformasiya Texnologiyaları',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('tutor', 'teacher', 'student')),
        department TEXT DEFAULT 'Kompüter Elmləri və Mühəndisliyi',
        group_id INTEGER REFERENCES student_groups(id) ON DELETE SET NULL,
        must_change_password INTEGER DEFAULT 0,
        initial_password TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL,
        title TEXT NOT NULL,
        semester TEXT NOT NULL,
        tutor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        group_id INTEGER REFERENCES student_groups(id) ON DELETE SET NULL,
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

    CREATE TABLE IF NOT EXISTS course_materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        section TEXT NOT NULL CHECK(section IN ('syllabus', 'lessons', 'assignments')),
        title TEXT NOT NULL,
        description TEXT,
        material_type TEXT NOT NULL CHECK(material_type IN ('pdf', 'image', 'word', 'powerpoint', 'video', 'link')),
        file_name TEXT,
        file_path TEXT,
        link_url TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS course_attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        total_hours INTEGER NOT NULL DEFAULT 60,
        absence_limit_hours INTEGER NOT NULL DEFAULT 15,
        absent_hours INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(course_id, student_id)
    );
    """)

    # Migrations for existing databases
    cursor.execute("PRAGMA table_info(users)")
    user_cols = {row["name"] for row in cursor.fetchall()}
    if "group_id" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN group_id INTEGER REFERENCES student_groups(id)")
    if "must_change_password" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER DEFAULT 0")
    if "initial_password" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN initial_password TEXT")

    cursor.execute("PRAGMA table_info(courses)")
    course_cols = {row["name"] for row in cursor.fetchall()}
    if "group_id" not in course_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN group_id INTEGER REFERENCES student_groups(id)")

    cursor.execute("PRAGMA table_info(exam_submissions)")
    sub_cols = {row["name"] for row in cursor.fetchall()}
    if "page_count" not in sub_cols:
        cursor.execute("ALTER TABLE exam_submissions ADD COLUMN page_count INTEGER DEFAULT 1")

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


# ---------------- GROUP OPERATIONS ----------------

def create_student_group(name: str, faculty: str = "Kompüter Elmləri və İnformasiya Texnologiyaları") -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO student_groups (name, faculty) VALUES (?, ?)",
        (name.strip(), faculty.strip())
    )
    gid = cursor.lastrowid
    conn.commit()
    conn.close()
    return gid


def list_student_groups() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT g.*,
               (SELECT COUNT(*) FROM users WHERE group_id = g.id AND role = 'student') as student_count,
               (SELECT COUNT(*) FROM courses WHERE group_id = g.id) as course_count
        FROM student_groups g
        ORDER BY g.name ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


def get_student_group_by_id(group_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM student_groups WHERE id = ?", (group_id,))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def list_students_by_group(group_id: int) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, email, full_name, role, department, group_id, must_change_password, initial_password, created_at
        FROM users
        WHERE group_id = ? AND role = 'student'
        ORDER BY full_name ASC
    """, (group_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


# ---------------- USER OPERATIONS ----------------

def create_user(
    email: str,
    password_raw: str,
    full_name: str,
    role: str,
    department: str = "Kompüter Elmləri",
    group_id: Optional[int] = None,
    must_change_password: bool = False,
    initial_password: Optional[str] = None
) -> int:
    """Create a new user with safely hashed password."""
    conn = get_db_connection()
    cursor = conn.cursor()
    pwd_hash = hash_password(password_raw)
    cursor.execute("""
        INSERT INTO users (email, password_hash, full_name, role, department, group_id, must_change_password, initial_password)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        email.strip().lower(),
        pwd_hash,
        full_name.strip(),
        role,
        department,
        group_id,
        1 if must_change_password else 0,
        initial_password or (password_raw if must_change_password else None)
    ))
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


def update_user_password(user_id: int, new_password_raw: str):
    """Update password, mark must_change_password as False, and clear initial_password."""
    conn = get_db_connection()
    cursor = conn.cursor()
    new_hash = hash_password(new_password_raw)
    cursor.execute("""
        UPDATE users
        SET password_hash = ?, must_change_password = 0, initial_password = NULL
        WHERE id = ?
    """, (new_hash, user_id))
    conn.commit()
    conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Fetch user by email address."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.*, g.name as group_name, g.faculty as group_faculty
        FROM users u
        LEFT JOIN student_groups g ON u.group_id = g.id
        WHERE u.email = ?
    """, (email.strip().lower(),))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Fetch user by primary key ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.email, u.full_name, u.role, u.department, u.group_id,
               u.must_change_password, u.initial_password, u.created_at,
               g.name as group_name, g.faculty as group_faculty
        FROM users u
        LEFT JOIN student_groups g ON u.group_id = g.id
        WHERE u.id = ?
    """, (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row_to_dict(row)


def list_users_by_role(role: str) -> List[Dict[str, Any]]:
    """List all users having a specified role."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.email, u.full_name, u.role, u.department, u.group_id,
               u.must_change_password, u.initial_password,
               g.name as group_name
        FROM users u
        LEFT JOIN student_groups g ON u.group_id = g.id
        WHERE u.role = ?
        ORDER BY u.full_name
    """, (role,))
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


# ---------------- COURSE & EXAM OPERATIONS ----------------

def create_course(
    code: str,
    title: str,
    semester: str,
    tutor_id: int,
    teacher_id: int,
    group_id: Optional[int] = None
) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO courses (code, title, semester, tutor_id, teacher_id, group_id) VALUES (?, ?, ?, ?, ?, ?)",
        (code.strip().upper(), title.strip(), semester.strip(), tutor_id, teacher_id, group_id)
    )
    cid = cursor.lastrowid
    conn.commit()
    conn.close()
    return cid


def list_courses(user_id: Optional[int] = None, role: Optional[str] = None, group_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """List courses filtered by role, user ID, or group ID."""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT c.*,
               tu.full_name as tutor_name, tu.email as tutor_email,
               te.full_name as teacher_name, te.email as teacher_email,
               g.name as group_name,
               (SELECT COUNT(*) FROM exams WHERE course_id = c.id) as exam_count
        FROM courses c
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        LEFT JOIN student_groups g ON c.group_id = g.id
    """
    conditions = []
    params = []

    if role == "tutor" and user_id:
        conditions.append("c.tutor_id = ?")
        params.append(user_id)
    elif role == "teacher" and user_id:
        conditions.append("c.teacher_id = ?")
        params.append(user_id)

    if group_id:
        conditions.append("c.group_id = ?")
        params.append(group_id)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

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
               te.full_name as teacher_name, te.email as teacher_email,
               g.name as group_name
        FROM courses c
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        LEFT JOIN student_groups g ON c.group_id = g.id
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
        SELECT e.*, c.code as course_code, c.title as course_title, c.semester, c.group_id,
               c.tutor_id, c.teacher_id,
               tu.full_name as tutor_name,
               te.full_name as teacher_name,
               g.name as group_name
        FROM exams e
        JOIN courses c ON e.course_id = c.id
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        LEFT JOIN student_groups g ON c.group_id = g.id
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
        SELECT e.*, c.code as course_code, c.title as course_title, c.group_id,
               c.tutor_id, c.teacher_id,
               g.name as group_name,
               (SELECT COUNT(*) FROM exam_submissions WHERE exam_id = e.id) as submission_count,
               (SELECT COUNT(*) FROM exam_submissions s JOIN evaluations ev ON s.id = ev.submission_id WHERE s.exam_id = e.id) as graded_count
        FROM exams e
        JOIN courses c ON e.course_id = c.id
        LEFT JOIN student_groups g ON c.group_id = g.id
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
    content_preview: str = "",
    page_count: int = 1
) -> Dict[str, Any]:
    """Create exam submission with generated anonymous code and page count."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT anonymous_code FROM exam_submissions WHERE exam_id = ?", (exam_id,))
    existing_codes = {r["anonymous_code"] for r in cursor.fetchall()}
    anon_code = generate_anonymous_code(existing_codes)

    cursor.execute("""
        INSERT INTO exam_submissions (exam_id, student_id, anonymous_code, file_name, file_path, file_type, content_preview, page_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (exam_id, student_id, anon_code, file_name, file_path, file_type, content_preview, page_count))

    sub_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "id": sub_id,
        "exam_id": exam_id,
        "student_id": student_id,
        "anonymous_code": anon_code,
        "file_name": file_name,
        "file_path": file_path,
        "page_count": page_count
    }


def list_submissions_for_tutor(exam_id: int) -> List[Dict[str, Any]]:
    """Tutor view: sees both student real identity and anonymous code."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*, u.full_name as student_name, u.email as student_email,
               ev.total_score, ev.feedback, ev.criteria_scores_json, ev.graded_at,
               imp.activity_tag, imp.prior_impression_score,
               g.name as group_name
        FROM exam_submissions s
        JOIN users u ON s.student_id = u.id
        LEFT JOIN student_groups g ON u.group_id = g.id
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


def get_submission_by_id(submission_id: int) -> Optional[Dict[str, Any]]:
    """Retrieve full submission record by ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*, e.course_id, e.title as exam_title, e.exam_type, e.status as exam_status,
               c.tutor_id, c.teacher_id, c.code as course_code
        FROM exam_submissions s
        JOIN exams e ON s.exam_id = e.id
        JOIN courses c ON e.course_id = c.id
        WHERE s.id = ?
    """, (submission_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_submission_by_filename(file_name: str) -> Optional[Dict[str, Any]]:
    """Retrieve submission record by file_name."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*, e.course_id, e.title as exam_title, e.exam_type, e.status as exam_status,
               c.tutor_id, c.teacher_id, c.code as course_code
        FROM exam_submissions s
        JOIN exams e ON s.exam_id = e.id
        JOIN courses c ON e.course_id = c.id
        WHERE s.file_name = ?
        LIMIT 1
    """, (file_name,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def list_submissions_for_teacher(teacher_id: int, exam_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Teacher view: STRICTLY ANONYMOUS.
    Contains NO student_name, student_email, or student_id.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT s.id as submission_id, s.exam_id, s.anonymous_code, s.page_count,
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

    cursor.execute("UPDATE exams SET status = 'revealed_and_distributed' WHERE id = ?", (exam_id,))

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
    Returns the requesting student's group courses, Midterm and Final exam grades,
    detailed rubric criteria breakdown, and feedback.
    Shows ALL subjects belonging to student's group!
    Never returns other students' data or anonymous codes.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT u.id, u.full_name, u.email, u.group_id, g.name as group_name, g.faculty as group_faculty
        FROM users u
        LEFT JOIN student_groups g ON u.group_id = g.id
        WHERE u.id = ?
    """, (student_id,))
    student = cursor.fetchone()
    if not student:
        conn.close()
        return {"student_id": student_id, "courses": [], "summary": {}}

    student_group_id = student["group_id"]

    # Select all courses belonging to student's group OR where student has exam submissions
    if student_group_id:
        cursor.execute("""
            SELECT DISTINCT c.id, c.code, c.title, c.semester, c.group_id,
                   tu.full_name as tutor_name, te.full_name as teacher_name
            FROM courses c
            JOIN users tu ON c.tutor_id = tu.id
            JOIN users te ON c.teacher_id = te.id
            WHERE c.group_id = ? OR c.id IN (
                SELECT e.course_id FROM exams e JOIN exam_submissions s ON s.exam_id = e.id WHERE s.student_id = ?
            )
            ORDER BY c.code ASC
        """, (student_group_id, student_id))
    else:
        cursor.execute("""
            SELECT DISTINCT c.id, c.code, c.title, c.semester, c.group_id,
                   tu.full_name as tutor_name, te.full_name as teacher_name
            FROM courses c
            JOIN users tu ON c.tutor_id = tu.id
            JOIN users te ON c.teacher_id = te.id
            WHERE c.id IN (
                SELECT e.course_id FROM exams e JOIN exam_submissions s ON s.exam_id = e.id WHERE s.student_id = ?
            )
            ORDER BY c.code ASC
        """, (student_id,))

    course_rows = cursor.fetchall()
    courses_list = []
    total_gpa_score = 0.0
    graded_count = 0

    for c in course_rows:
        cid = c["id"]
        course_obj = {
            "course_id": cid,
            "course_code": c["code"],
            "course_title": c["title"],
            "semester": c["semester"],
            "tutor_name": c["tutor_name"],
            "teacher_name": c["teacher_name"],
            "midterm": None,
            "final": None,
        }

        cursor.execute("""
            SELECT e.id as exam_id, e.title as exam_title, e.exam_type, e.max_score, e.status as exam_status,
                   s.id as submission_id, s.file_name, s.page_count, s.submission_date,
                   ev.total_score, ev.feedback, ev.criteria_scores_json, ev.graded_at
            FROM exams e
            LEFT JOIN exam_submissions s ON (s.exam_id = e.id AND s.student_id = ?)
            LEFT JOIN evaluations ev ON s.id = ev.submission_id
            WHERE e.course_id = ?
            ORDER BY e.exam_type DESC
        """, (student_id, cid))
        exam_rows = cursor.fetchall()

        for er in exam_rows:
            etype = er["exam_type"]
            is_revealed = (er["exam_status"] == "revealed_and_distributed")
            has_submission = (er["submission_id"] is not None)

            if is_revealed:
                status_label = "Nəticə Açıqlandı"
            elif er["total_score"] is not None:
                status_label = "Yoxlanılıb (Açıqlanma gözləyir)"
            elif has_submission:
                status_label = "Vərəq Təhvil Verilib (Yoxlanılır)"
            else:
                status_label = "İmtahan vərəqi gözlənilir"

            exam_data = {
                "exam_id": er["exam_id"],
                "exam_title": er["exam_title"],
                "exam_type": etype,
                "max_score": er["max_score"],
                "status": er["exam_status"],
                "status_label_az": status_label,
                "has_submission": has_submission,
                "is_revealed": is_revealed,
                "file_name": er["file_name"] if has_submission else None,
                "page_count": er["page_count"] if has_submission else 1,
                "submission_date": er["submission_date"] if has_submission else None,
                "total_score": er["total_score"] if is_revealed else None,
                "feedback": er["feedback"] if is_revealed else None,
                "criteria_scores": json.loads(er["criteria_scores_json"]) if (is_revealed and er["criteria_scores_json"]) else None,
                "graded_at": er["graded_at"] if is_revealed else None,
            }

            if is_revealed and er["total_score"] is not None:
                total_gpa_score += float(er["total_score"])
                graded_count += 1

            if etype == "Midterm":
                course_obj["midterm"] = exam_data
            elif etype == "Final":
                course_obj["final"] = exam_data

        # Attach Blackboard sections
        course_obj["syllabus"] = list_course_materials(cid, section="syllabus")
        course_obj["lessons"] = list_course_materials(cid, section="lessons")
        course_obj["assignments"] = list_course_materials(cid, section="assignments")
        att = get_student_course_attendance(student_id, cid)
        course_obj["attendance"] = att if att else {
            "total_hours": 60,
            "absence_limit_hours": 15,
            "absent_hours": 0,
            "percentage": 0.0,
            "status_az": "Normal Davamiyyət",
            "is_warning": False,
            "is_exceeded": False,
            "notes": "Qayıb qeydə alınmayıb."
        }

        courses_list.append(course_obj)

    conn.close()

    avg_score = round(total_gpa_score / graded_count, 1) if graded_count > 0 else 0.0

    return {
        "student_id": student_id,
        "student_name": student["full_name"],
        "group_id": student["group_id"],
        "group_name": student["group_name"] or "Təyin edilməyib",
        "group_faculty": student["group_faculty"] or "Kompüter Elmləri",
        "courses": courses_list,
        "summary": {
            "enrolled_courses_count": len(courses_list),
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


# ---------------- BLACKBOARD COURSE MATERIALS & ATTENDANCE ----------------

def create_course_material(
    course_id: int,
    section: str,
    title: str,
    description: str = "",
    material_type: str = "pdf",
    file_name: Optional[str] = None,
    file_path: Optional[str] = None,
    link_url: Optional[str] = None
) -> int:
    """Add course material (Sillabus, Dərslər, Tapşırıqlar) with type (pdf, image, word, powerpoint, video, link)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO course_materials (course_id, section, title, description, material_type, file_name, file_path, link_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (course_id, section, title, description or "", material_type, file_name, file_path, link_url))
    mat_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return mat_id


def list_course_materials(course_id: int, section: Optional[str] = None) -> List[Dict[str, Any]]:
    """List materials for a course, optionally filtered by section."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if section:
        cursor.execute("""
            SELECT * FROM course_materials
            WHERE course_id = ? AND section = ?
            ORDER BY id ASC
        """, (course_id, section))
    else:
        cursor.execute("""
            SELECT * FROM course_materials
            WHERE course_id = ?
            ORDER BY section ASC, id ASC
        """, (course_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows_to_dicts(rows)


def get_course_material_by_id(material_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM course_materials WHERE id = ?", (material_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def delete_course_material(material_id: int) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM course_materials WHERE id = ?", (material_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def record_or_update_attendance(
    course_id: int,
    student_id: int,
    absent_hours: int,
    total_hours: int = 60,
    absence_limit_hours: int = 15,
    notes: str = ""
) -> Dict[str, Any]:
    """
    Record or update attendance for a student.
    Triggers automatic Azerbaijani notification when student approaches (>= 75%) or exceeds (>= 100%) absence limit.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO course_attendance (course_id, student_id, total_hours, absence_limit_hours, absent_hours, notes, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(course_id, student_id) DO UPDATE SET
            total_hours = excluded.total_hours,
            absence_limit_hours = excluded.absence_limit_hours,
            absent_hours = excluded.absent_hours,
            notes = excluded.notes,
            updated_at = CURRENT_TIMESTAMP
    """, (course_id, student_id, total_hours, absence_limit_hours, absent_hours, notes or ""))

    conn.commit()

    # Get course and student details for notification
    cursor.execute("SELECT code, title FROM courses WHERE id = ?", (course_id,))
    course = cursor.fetchone()
    cursor.execute("SELECT full_name FROM users WHERE id = ?", (student_id,))
    student = cursor.fetchone()

    percent_used = round((absent_hours / max(absence_limit_hours, 1)) * 100, 1)
    status_az = "Normal"
    is_warning = False
    is_exceeded = False

    c_code = course["code"] if course else f"Fənn #{course_id}"
    c_title = course["title"] if course else ""
    s_name = student["full_name"] if student else "Tələbə"

    if absent_hours >= absence_limit_hours:
        status_az = "Qayıb Limiti Aşıldı"
        is_exceeded = True
        notif_type = "attendance_critical"
        notif_title = f"⚠️ Qayıb Limiti Aşıldı: {c_code}"
        notif_msg = (
            f"Hörmətli {s_name}, {c_title} ({c_code}) fənni üzrə icazə verilən qayıb limitini "
            f"({absence_limit_hours} saat) aşdınız! Cari qayıbınız: {absent_hours} saat ({percent_used}%). "
            f"Universitet qaydalarına əsasən imtahana buraxılmama riski mövcuddur. Təcili tyutorunuzla əlaqə saxlayın."
        )
        # Avoid duplicate spam for the exact same warning state if already present and unread
        cursor.execute(
            "SELECT id FROM notifications WHERE user_id = ? AND type = ? AND title LIKE ? AND is_read = 0",
            (student_id, notif_type, f"%{c_code}%")
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO notifications (user_id, title, message, type) VALUES (?, ?, ?, ?)",
                (student_id, notif_title, notif_msg, notif_type)
            )
            conn.commit()
    elif absent_hours >= (0.75 * absence_limit_hours):
        status_az = "Limitə Yaxınlaşır"
        is_warning = True
        notif_type = "attendance_warning"
        notif_title = f"⚠️ Qayıb Limitinə Yaxınlaşma Xəbərdarlığı: {c_code}"
        notif_msg = (
            f"Hörmətli {s_name}, {c_title} ({c_code}) fənni üzrə qayıb limitinə yaxınlaşırsınız. "
            f"İcazə verilən limit: {absence_limit_hours} saat, cari qayıbınız: {absent_hours} saat ({percent_used}%). "
            f"Dərslərdə mütəmadi iştirak etməyiniz xahiş olunur."
        )
        cursor.execute(
            "SELECT id FROM notifications WHERE user_id = ? AND type = ? AND title LIKE ? AND is_read = 0",
            (student_id, notif_type, f"%{c_code}%")
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO notifications (user_id, title, message, type) VALUES (?, ?, ?, ?)",
                (student_id, notif_title, notif_msg, notif_type)
            )
            conn.commit()

    conn.close()

    return {
        "course_id": course_id,
        "student_id": student_id,
        "total_hours": total_hours,
        "absence_limit_hours": absence_limit_hours,
        "absent_hours": absent_hours,
        "percentage": percent_used,
        "status_az": status_az,
        "is_warning": is_warning,
        "is_exceeded": is_exceeded,
        "notes": notes
    }


def get_course_attendance(course_id: int, student_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """List attendance for all students or a specific student in a course."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if student_id:
        cursor.execute("""
            SELECT ca.*, u.full_name as student_name, u.email as student_email, g.name as group_name
            FROM course_attendance ca
            JOIN users u ON ca.student_id = u.id
            LEFT JOIN student_groups g ON u.group_id = g.id
            WHERE ca.course_id = ? AND ca.student_id = ?
        """, (course_id, student_id))
    else:
        cursor.execute("""
            SELECT ca.*, u.full_name as student_name, u.email as student_email, g.name as group_name
            FROM course_attendance ca
            JOIN users u ON ca.student_id = u.id
            LEFT JOIN student_groups g ON u.group_id = g.id
            WHERE ca.course_id = ?
            ORDER BY u.full_name ASC
        """, (course_id,))
    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        d = dict(r)
        limit = max(d.get("absence_limit_hours") or 15, 1)
        absent = d.get("absent_hours") or 0
        pct = round((absent / limit) * 100, 1)
        d["percentage"] = pct
        if absent >= limit:
            d["status_az"] = "Qayıb Limiti Aşıldı"
            d["is_exceeded"] = True
            d["is_warning"] = False
        elif absent >= 0.75 * limit:
            d["status_az"] = "Limitə Yaxınlaşır"
            d["is_exceeded"] = False
            d["is_warning"] = True
        else:
            d["status_az"] = "Normal Davamiyyət"
            d["is_exceeded"] = False
            d["is_warning"] = False
        result.append(d)
    return result


def get_student_course_attendance(student_id: int, course_id: int) -> Optional[Dict[str, Any]]:
    records = get_course_attendance(course_id, student_id=student_id)
    return records[0] if records else None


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
    """Seed comprehensive demo data for university roles, groups, courses, and accounts."""
    init_db()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as cnt FROM users")
    if cursor.fetchone()["cnt"] > 0:
        conn.close()
        return
    conn.close()

    # 1. Create Student Groups
    g1_id = create_student_group("Qrup-101", "Kompüter Mühəndisliyi - 1-ci kurs")
    g2_id = create_student_group("Qrup-202", "İnformasiya Texnologiyaları - 2-ci kurs")

    # 2. Create Tutor and Teacher
    tutor_id = create_user(
        email="tyutor@univer.edu.az",
        password_raw="tyutor123*",
        full_name="Leyla Məmmədova",
        role="tutor",
        department="Tədris və İmtahan Şöbəsi"
    )

    teacher_id = create_user(
        email="muellim@univer.edu.az",
        password_raw="muellim123*",
        full_name="Prof. Dr. Rəşad Əliyev",
        role="teacher",
        department="Kompüter Mühəndisliyi Kafedrası"
    )

    # 3. Create Students (Provisioned)
    # Student 1: Established student (already changed password)
    s1_id = create_user(
        email="ku312313@univer.edu.az",
        password_raw="elekber123499*",
        full_name="Ələkbər Sadıqov",
        role="student",
        department="Kompüter Mühəndisliyi",
        group_id=g1_id,
        must_change_password=False
    )

    # Student 2: Newly provisioned student by tutor with initial password -> MUST CHANGE PASSWORD ON FIRST LOGIN!
    s2_id = create_user(
        email="telebe.yeni@univer.edu.az",
        password_raw="start1234*",
        full_name="Murad Hüseynov",
        role="student",
        department="Kompüter Mühəndisliyi",
        group_id=g1_id,
        must_change_password=True,
        initial_password="start1234*"
    )

    # Student 3 & 4
    s3_id = create_user(
        email="aytac.h@univer.edu.az",
        password_raw="telebe123*",
        full_name="Aytac Həsənova",
        role="student",
        department="Kompüter Mühəndisliyi",
        group_id=g1_id,
        must_change_password=False
    )

    s4_id = create_user(
        email="kamran.v@univer.edu.az",
        password_raw="telebe123*",
        full_name="Kamran Vəliyev",
        role="student",
        department="Kompüter Mühəndisliyi",
        group_id=g1_id,
        must_change_password=False
    )

    # 4. Group Courses (All belonging to Qrup-101)
    # Course 1: Riyazi Analiz
    c_math = create_course("MATH101", "Riyazi Analiz", "2026 Payız", tutor_id, teacher_id, group_id=g1_id)
    # Course 2: Diskret Riyaziyyat
    c_disc = create_course("MATH102", "Diskret Riyaziyyat", "2026 Payız", tutor_id, teacher_id, group_id=g1_id)
    # Course 3: Alqoritmlər və Məlumat Strukturları
    c_algo = create_course("CS101", "Alqoritmlər və Məlumat Strukturları", "2026 Payız", tutor_id, teacher_id, group_id=g1_id)
    # Course 4: Akademik Xarici Dil
    c_lang = create_course("LANG101", "Akademik Xarici Dil", "2026 Payız", tutor_id, teacher_id, group_id=g1_id)

    # Course for Qrup-202 (demonstrating group isolation)
    c_db = create_course("CS304", "Verilənlər Bazasının İdarəedilməsi", "2026 Payız", tutor_id, teacher_id, group_id=g2_id)

    # 5. Rubrics & Exams
    rubric_cs = [
        {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "description": "Tələbənin həllinin riyazi və məntiqi tamlığı"},
        {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "description": "Təmiz arxitektura, dəyişənlərin adlandırılması"},
        {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "description": "Vaxt və yaddaş sərfiyyatının analizi"}
    ]

    rubric_math = [
        {"name": "Teoremlərin İsbati və Aksiomlar", "max_points": 40, "description": "Riyazi isbat addımlarının tamlığı"},
        {"name": "İnteqral və Diferensial Hesablama", "max_points": 35, "description": "Dəqiq həll nəticəsi"},
        {"name": "Həndəsi və Funksional Təhlil", "max_points": 25, "description": "Qrafik və funksiya analizi"}
    ]

    # CS101 Midterm (Graded & Revealed to Students)
    e_algo_midterm = create_exam(c_algo, "CS101 Aralıq İmtahanı (Midterm)", "Midterm", 100.0, rubric_cs)

    # CS101 Final (Assigned to Teacher, in blind grading queue)
    e_algo_final = create_exam(c_algo, "CS101 Yekun İmtahanı (Final)", "Final", 100.0, rubric_cs)
    update_exam_status(e_algo_final, "assigned_to_teacher")

    # MATH101 Midterm (Graded by Teacher, waiting for tutor reveal)
    e_math_midterm = create_exam(c_math, "MATH101 Aralıq İmtahanı (Midterm)", "Midterm", 100.0, rubric_math)
    update_exam_status(e_math_midterm, "graded")

    # 6. Sample Physical Exam Sheets
    samples_dir = UPLOAD_DIR / "samples"
    os.makedirs(samples_dir, exist_ok=True)

    def write_sample(filename: str, content: str) -> str:
        filepath = samples_dir / filename
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return str(filepath)

    f1 = write_sample(
        "CS101_Midterm_Paper_S1.pdf",
        "=== QARABAĞ UNİVERSİTETİ / İMTAHAN VƏRƏQİ ===\n"
        "Fənn: CS101 Alqoritmlər və Məlumat Strukturları (Qrup-101)\n"
        "Sual 1: Red-Black Trees balanslaşdırma və rotasiya qaydaları.\n"
        "Həll: O(log n) axtarış və dinamik balans rotasiyaları mükəmməl çəkilib.\n"
        "Sual 2: Dinamik Proqramlaşdırma (LIS).\n"
        "Həll: O(n log n) binar axtarış modeli tətbiq olunub."
    )
    f2 = write_sample("CS101_Midterm_Paper_S2.pdf", "CS101 Aralıq İmtahanı - Ağaclar və Dinamik Proqramlaşdırma həlli")
    f3 = write_sample("CS101_Midterm_Paper_S3.pdf", "CS101 Aralıq İmtahanı - Qraf həlləri və binar axtarış")
    f4 = write_sample("CS101_Midterm_Paper_S4.pdf", "CS101 Aralıq İmtahanı - Rekursiv və iterativ alqoritmlər")

    # Prior impressions for Fairness/Bias detection
    seed_impression(c_algo, s1_id, "Sakit / Az iştirak edən", 62.0, "Dərslərdə çox sakitdir.")
    seed_impression(c_algo, s3_id, "Sakit / Az iştirak edən", 68.0, "Sakit tələbədir.")
    seed_impression(c_algo, s4_id, "Fəal / Çox danışan", 90.0, "Dərsdə daim danışır.")

    # Submissions for CS101 Midterm
    sub1 = create_submission(e_algo_midterm, s1_id, "CS101_Midterm_Paper_S1.pdf", f1, "pdf", "Red-Black Trees və LIS O(n log n)")
    sub3 = create_submission(e_algo_midterm, s3_id, "CS101_Midterm_Paper_S3.pdf", f3, "pdf", "Dinamik DP həlli")
    sub4 = create_submission(e_algo_midterm, s4_id, "CS101_Midterm_Paper_S4.pdf", f4, "pdf", "Rekursiv alqoritm izahı")

    # Teacher Grades under ANONYMOUS rubric:
    # Notice: Ələkbər (sub1) gets 95.0 because the technical solution is brilliant!
    save_or_update_evaluation(
        sub1["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 39, "comment": "Mükəmməl riyazi isbat"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 28, "comment": "Təmiz arxitektura"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 28, "comment": "O(n log n) optimal yanaşma"}
        ],
        "Əla iş! Anonim vərəqdəki həll alqoritmik cəhətdən ən yüksək səviyyədə işlənmişdir."
    )

    save_or_update_evaluation(
        sub3["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 34, "comment": "Yaxşı həll"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 26, "comment": "Səliqəli kod"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 25, "comment": "Düzgün hesablanıb"}
        ],
        "Gözəl həll və səliqəli yazı."
    )

    save_or_update_evaluation(
        sub4["id"], teacher_id,
        [
            {"name": "Alqoritm Məntiqi və Düzgünlük", "max_points": 40, "points": 28, "comment": "Bəzi addımlar buraxılıb"},
            {"name": "Kod və Struktur Keyfiyyəti", "max_points": 30, "points": 24, "comment": "Normal"},
            {"name": "Asimptotik Mürəkkəblik (Big-O)", "max_points": 30, "points": 22, "comment": "Analiz tam deyil"}
        ],
        "Praktik həll var, amma alqoritm isbatı zəifdir."
    )

    # Reveal & Distribute CS101 Midterm
    reveal_and_distribute_exam_grades(e_algo_midterm, tutor_id)

    # Submissions for CS101 Final (Waiting for teacher in anonymous queue)
    f_final_1 = write_sample("CS101_Final_Paper_S1.pdf", "CS101 Yekun İmtahan İşi - Qraf alqoritmləri, Dijkstra və A* həlləri")
    f_final_2 = write_sample("CS101_Final_Paper_S2.pdf", "CS101 Yekun İmtahan İşi - Prim və Kruskal MST alqoritmləri")
    create_submission(e_algo_final, s1_id, "CS101_Final_Paper_S1.pdf", f_final_1, "pdf", "Dijkstra və A* optimal yol")
    create_submission(e_algo_final, s2_id, "CS101_Final_Paper_S2.pdf", f_final_2, "pdf", "Prim və Kruskal MST")

    # Submissions for MATH101 Midterm (Graded, waiting for tutor reveal)
    f_math_1 = write_sample("MATH101_Midterm_Paper_S1.pdf", "MATH101 Aralıq İmtahan İşi - Teylor sırası və qeyri-müəyyən inteqral")
    sub_math1 = create_submission(e_math_midterm, s1_id, "MATH101_Midterm_Paper_S1.pdf", f_math_1, "pdf", "Teylor çoxhədlisi və inteqral həlləri")
    save_or_update_evaluation(
        sub_math1["id"], teacher_id,
        [
            {"name": "Teoremlərin İsbati və Aksiomlar", "max_points": 40, "points": 38, "comment": "Dəqiq isbat"},
            {"name": "İnteqral və Diferensial Hesablama", "max_points": 35, "points": 33, "comment": "Hesablama düzgündür"},
            {"name": "Həndəsi və Funksional Təhlil", "max_points": 25, "points": 24, "comment": "Qrafik analizi tamdır"}
        ],
        "Riyazi analiz üzrə nümunəvi imtahan işi."
    )

    # Notifications
    create_notification(
        tutor_id,
        "Portal Hazırdır",
        "Qrup-101 tələbələri və fənləri uğurla sistemə daxil edildi. Tələbə hesablarını idarə edə bilərsiniz.",
        "system"
    )
    create_notification(
        s2_id,
        "Şəxsi Hesabınız Açıldı",
        "Tyutor tərəfindən şəxsi tələbə kabinetiniz açıldı. Təhlükəsizlik məqsədilə ilk girişdə şəxsi şifrənizi təyin edin.",
        "system"
    )

    # 7. Blackboard Course Materials (Sillabus, Dərslər, Tapşırıqlar)
    # Materials for CS101 (Alqoritmlər və Məlumat Strukturları)
    syl_pdf = write_sample("CS101_Sillabus_2026.pdf", "CS101 Fənn Sillabusu: Alqoritmlər və Məlumat Strukturları. Həftəlik mövzular, kredit balı və qiymətləndirmə meyarları.")
    create_course_material(
        course_id=c_algo,
        section="syllabus",
        title="CS101 Rəsmi Fənn Sillabusu (2026)",
        description="Fənnin məqsədi, tədris planı, həftəlik mövzular və imtahan bal bölgüsü.",
        material_type="pdf",
        file_name="CS101_Sillabus_2026.pdf",
        file_path=syl_pdf
    )

    d1_pptx = write_sample("CS101_Ders_01_Murekkeblik.pptx", "CS101 Mühazirə 1: Alqoritmlərin asimptotik analizi və Big-O slaydı.")
    create_course_material(
        course_id=c_algo,
        section="lessons",
        title="Mühazirə 1: Asimptotik Analiz və Big-O Notasiyası",
        description="Vaxt və yaddaş mürəkkəbliyinin riyazi qiymətləndirilməsi təqdimatı.",
        material_type="powerpoint",
        file_name="CS101_Ders_01_Murekkeblik.pptx",
        file_path=d1_pptx
    )

    d2_pdf = write_sample("CS101_Ders_02_Agaclar.pdf", "CS101 Mühazirə 2: Binar Axtarış Ağacları, Balanslaşdırma və AVL rotasiyaları.")
    create_course_material(
        course_id=c_algo,
        section="lessons",
        title="Mühazirə 2: Binar Axtarış Ağacları və AVL",
        description="Ağac strukturlarında axtarış, əlavəetmə və rotasiya mexanizmləri.",
        material_type="pdf",
        file_name="CS101_Ders_02_Agaclar.pdf",
        file_path=d2_pdf
    )

    create_course_material(
        course_id=c_algo,
        section="lessons",
        title="Mühazirə 3: Qraf Alqoritmləri və Dijkstra (Video)",
        description="Qraf üzərində ən qısa yolun tapılması alqoritminin video izahı.",
        material_type="video",
        link_url="https://www.youtube.com/watch?v=CS101_Qraf_Dijkstra"
    )

    lab1_docx = write_sample("CS101_Laboratoriya_01.docx", "CS101 Laboratoriya İşi №1: Merge Sort və Quick Sort müqayisəli tətbiqi.")
    create_course_material(
        course_id=c_algo,
        section="assignments",
        title="Laboratoriya İşi №1: Sıralama Alqoritmlərinin Real Müqayisəsi",
        description="Python/C++ dilində böyük massivlər üzərində müqayisəli test aparılması və hesabatın hazırlanması.",
        material_type="word",
        file_name="CS101_Laboratoriya_01.docx",
        file_path=lab1_docx
    )

    create_course_material(
        course_id=c_algo,
        section="assignments",
        title="Fərdi Layihə: Şəhər Nəqliyyat Şəbəkəsi Simulyasiyası",
        description="Dijkstra və A* alqoritmlərindən istifadə edərək ən optimal yol planlaşdırma layihəsi.",
        material_type="link",
        link_url="https://github.com/qarabaq-uni/cs101-transport-project"
    )

    # Materials for MATH101 (Riyazi Analiz)
    math_syl = write_sample("MATH101_Sillabus_2026.pdf", "MATH101 Riyazi Analiz fənninin rəsmi sillabusu.")
    create_course_material(
        course_id=c_math,
        section="syllabus",
        title="MATH101 Riyazi Analiz Sillabusu",
        description="Limitlər, diferensial və inteqral hesablama proqramı.",
        material_type="pdf",
        file_name="MATH101_Sillabus_2026.pdf",
        file_path=math_syl
    )

    # 8. Student Attendance & Absence Tracking (Qayıb Limiti və Davamiyyət)
    # Student 1 (Ələkbər Sadıqov): Normal attendance
    record_or_update_attendance(c_algo, s1_id, absent_hours=4, total_hours=60, absence_limit_hours=15, notes="Dərslərdə müntəzəm iştirak edir.")
    record_or_update_attendance(c_math, s1_id, absent_hours=2, total_hours=60, absence_limit_hours=15, notes="Davamiyyət yüksəkdir.")

    # Student 2 (Murad Hüseynov): Approaching and exceeding limit
    # CS101: 12 hours out of 15 limit (80% -> warning notification)
    record_or_update_attendance(c_algo, s2_id, absent_hours=12, total_hours=60, absence_limit_hours=15, notes="Qayıb limitinə yaxınlaşır.")
    # MATH101: 16 hours out of 15 limit (106% -> critical limit exceeded notification)
    record_or_update_attendance(c_math, s2_id, absent_hours=16, total_hours=60, absence_limit_hours=15, notes="Qayıb limiti aşıldı! İmtahana buraxılmama riski.")

    # Student 3 & 4
    record_or_update_attendance(c_algo, s3_id, absent_hours=0, total_hours=60, absence_limit_hours=15, notes="Mükəmməl davamiyyət.")
    record_or_update_attendance(c_algo, s4_id, absent_hours=6, total_hours=60, absence_limit_hours=15, notes="Normal davamiyyət.")
