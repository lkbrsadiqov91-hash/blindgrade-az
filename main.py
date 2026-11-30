"""
BlindGrade AZ - Multi-role Anonymous Rubric Grading and Grade Portal.
Main FastAPI server implementation.
"""
import os
import json
from typing import Optional, List, Dict, Any
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import (
    STATIC_DIR, UPLOAD_DIR, ROLES, ROLE_LABELS_AZ, STATUS_LABELS_AZ, EXAM_TYPES
)
from auth import (
    hash_password, verify_password, generate_session_token,
    get_current_user_from_header, require_role
)
import database as db

app = FastAPI(
    title="BlindGrade AZ API",
    description="Universitetlər üçün Anonim Rubrik Qiymətləndirmə və Şəxsi Tələbə Portal Sistemi",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize and seed database on startup
@app.on_event("startup")
def on_startup():
    db.init_db()
    db.seed_initial_data()


# ---------------- SCHEMAS ----------------

class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=2)
    role: str = Field(..., pattern="^(tutor|teacher|student)$")
    department: Optional[str] = "Kompüter Elmləri və Mühəndisliyi"


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str


class CourseCreateRequest(BaseModel):
    code: str
    title: str
    semester: str
    teacher_id: int


class RubricCriterion(BaseModel):
    name: str
    max_points: float
    description: Optional[str] = ""


class ExamCreateRequest(BaseModel):
    course_id: int
    title: str
    exam_type: str = Field(..., pattern="^(Midterm|Final)$")
    max_score: float = 100.0
    rubric: List[RubricCriterion]


class GradeCriterionScore(BaseModel):
    name: str
    max_points: float
    points: float
    comment: Optional[str] = ""


class SubmitGradeRequest(BaseModel):
    criteria_scores: List[GradeCriterionScore]
    feedback: Optional[str] = ""


class ManualSubmissionCreateRequest(BaseModel):
    student_id: int
    file_name: str
    content_preview: Optional[str] = ""


# ---------------- AUTH & USER ENDPOINTS ----------------

@app.post("/api/auth/register", tags=["Authentication"])
def register(req: UserRegisterRequest):
    existing = db.get_user_by_email(req.email)
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Bu e-poçt ünvanı ilə artıq qeydiyyatdan keçilib."
        )

    user_id = db.create_user(
        email=req.email,
        password_raw=req.password,
        full_name=req.full_name,
        role=req.role,
        department=req.department or "Kompüter Elmləri"
    )

    user = db.get_user_by_id(user_id)
    token = generate_session_token(user_id, req.role)

    # Initial notification
    db.create_notification(
        user_id=user_id,
        title="Qeydiyyat Uğurla Tamamlandı",
        message=f"Xoş gəlmisiniz, {req.full_name}! Şəxsi kabinetiniz hazırdır.",
        type_str="system"
    )

    return {
        "success": True,
        "token": token,
        "user": user,
        "role_label_az": ROLE_LABELS_AZ.get(req.role, req.role)
    }


@app.post("/api/auth/login", tags=["Authentication"])
def login(req: UserLoginRequest):
    user_record = db.get_user_by_email(req.email)
    if not user_record:
        raise HTTPException(
            status_code=401,
            detail="E-poçt ünvanı və ya şifrə yanlışdır."
        )

    if not verify_password(req.password, user_record["password_hash"]):
        raise HTTPException(
            status_code=401,
            detail="E-poçt ünvanı və ya şifrə yanlışdır."
        )

    token = generate_session_token(user_record["id"], user_record["role"])
    user = db.get_user_by_id(user_record["id"])

    return {
        "success": True,
        "token": token,
        "user": user,
        "role_label_az": ROLE_LABELS_AZ.get(user["role"], user["role"])
    }


@app.get("/api/auth/me", tags=["Authentication"])
def get_current_user_profile(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    unread_notifications = [
        n for n in db.get_user_notifications(user["id"]) if not n["is_read"]
    ]
    return {
        "user": user,
        "role_label_az": ROLE_LABELS_AZ.get(user["role"], user["role"]),
        "unread_notifications_count": len(unread_notifications)
    }


@app.post("/api/auth/logout", tags=["Authentication"])
def logout(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    return {"success": True, "message": "Sistemdən uğurla çıxış edildi."}


@app.get("/api/demo-accounts", tags=["Authentication"])
def get_demo_accounts():
    """Return pre-configured sample university accounts for rapid testing in Azerbaijani."""
    return [
        {
            "role": "tutor",
            "role_title_az": "Tyutor (İmtahan Koordinatoru)",
            "name": "Leyla Məmmədova",
            "email": "tyutor@univer.edu.az",
            "password": "tyutor123*",
            "description_az": "İmtahan vərəqlərini yükləyir, anonim kodlar təyin edir, yoxlamanı təsdiqləyir və nəticələri tələbələrə paylayır."
        },
        {
            "role": "teacher",
            "role_title_az": "Müəllim (Anonim Yoxlayıcı)",
            "name": "Prof. Dr. Rəşad Əliyev",
            "email": "muellim@univer.edu.az",
            "password": "muellim123*",
            "description_az": "Yalnız anonim vərəqləri (ANON-...) görür, tələbə adlarını heç vaxt görmədən rubrik meyarları üzrə balları daxil edir."
        },
        {
            "role": "student",
            "role_title_az": "Tələbə (Şəxsi Kabinet)",
            "name": "Ələkbər Sadıqov",
            "email": "ku312313@univer.edu.az",
            "password": "elekber123499*",
            "description_az": "Öz şəxsi kabinetinə daxil olur, Midterm və Final ballarını, rubrik meyarlarını və müəllim rəyini görür."
        },
        {
            "role": "student",
            "role_title_az": "Tələbə 2",
            "name": "Aytac Həsənova",
            "email": "aytac.h@univer.edu.az",
            "password": "telebe123*",
            "description_az": "Digər tələbə hesabı (yalnız öz fənlərini və şəxsi bildirişlərini görə bilər)."
        }
    ]


# ---------------- COURSE & EXAM MANAGEMENT ----------------

@app.get("/api/courses", tags=["Courses"])
def list_courses(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    return db.list_courses(user_id=user["id"], role=user["role"])


@app.post("/api/courses", tags=["Courses"])
def create_course(
    req: CourseCreateRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    cid = db.create_course(
        code=req.code,
        title=req.title,
        semester=req.semester,
        tutor_id=user["id"],
        teacher_id=req.teacher_id
    )
    return {"success": True, "course_id": cid}


@app.get("/api/teachers-list", tags=["Courses"])
def list_teachers(user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))):
    return db.list_users_by_role("teacher")


@app.get("/api/students-list", tags=["Courses"])
def list_students(user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))):
    return db.list_users_by_role("student")


@app.get("/api/exams", tags=["Exams"])
def list_exams(course_id: Optional[int] = None, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    exams = db.list_exams(course_id=course_id)
    # Add localized status labels
    for e in exams:
        e["status_label_az"] = STATUS_LABELS_AZ.get(e["status"], e["status"])
    return exams


@app.post("/api/exams", tags=["Exams"])
def create_exam(
    req: ExamCreateRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    rubric_dicts = [c.dict() for c in req.rubric]
    eid = db.create_exam(
        course_id=req.course_id,
        title=req.title,
        exam_type=req.exam_type,
        max_score=req.max_score,
        rubric=rubric_dicts
    )
    return {"success": True, "exam_id": eid}


@app.get("/api/exams/{exam_id}", tags=["Exams"])
def get_exam_details(exam_id: int, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")
    exam["status_label_az"] = STATUS_LABELS_AZ.get(exam["status"], exam["status"])
    return exam


# ---------------- TYUTOR SUBMISSION UPLOAD & WORKFLOW ----------------

@app.get("/api/exams/{exam_id}/submissions", tags=["Tutor Workflow"])
def list_submissions_for_tutor(
    exam_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")
    submissions = db.list_submissions_for_tutor(exam_id)
    return {
        "exam": exam,
        "submissions": submissions,
        "total_count": len(submissions)
    }


@app.post("/api/exams/{exam_id}/upload-submission", tags=["Tutor Workflow"])
async def upload_student_exam_sheet(
    exam_id: int,
    student_id: int = Form(...),
    preview_notes: Optional[str] = Form(""),
    file: Optional[UploadFile] = File(None),
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Tutor uploads student exam sheet (.pdf or image).
    System generates anonymous code (ANON-XXXX) so that when assigned to teacher,
    the teacher will only see the anonymous code and the sheet.
    """
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")

    student = db.get_user_by_id(student_id)
    if not student or student["role"] != "student":
        raise HTTPException(status_code=400, detail="Qeyd olunan tələbə mövcud deyil.")

    filename = f"Exam_{exam_id}_Student_{student_id}.pdf"
    target_path = UPLOAD_DIR / filename

    if file and file.filename:
        filename = f"Exam_{exam_id}_{file.filename}"
        target_path = UPLOAD_DIR / filename
        content = await file.read()
        with open(target_path, "wb") as f:
            f.write(content)
        file_ext = filename.split(".")[-1].lower()
    else:
        # Default mock exam sheet
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(
                f"=== BLINDGRADE AZ RƏQƏMSAL İMTAHAN VƏRƏQİ ===\n"
                f"İmtahan: {exam['title']} ({exam['exam_type']})\n"
                f"Fənn Kodu: {exam['course_code']}\n"
                f"Tələbənin Həlli:\n{preview_notes or 'İmtahan suallarının ətraflı cavabları və kod həlləri.'}\n"
            )
        file_ext = "pdf"

    try:
        sub = db.create_submission(
            exam_id=exam_id,
            student_id=student_id,
            file_name=filename,
            file_path=str(target_path),
            file_type=file_ext,
            content_preview=preview_notes or "Rəqəmsal imtahan vərəqi yükləndi"
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Bu tələbə artıq bu imtahan üzrə vərəq təqdim edib ({str(e)})."
        )

    return {
        "success": True,
        "submission": sub,
        "message": f"Vərəq uğurla yükləndi və anonim kod təyin edildi: {sub['anonymous_code']}"
    }


@app.post("/api/exams/{exam_id}/assign-to-teacher", tags=["Tutor Workflow"])
def assign_exam_to_teacher(
    exam_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """Tutor locks submissions and routes them to Teacher's blind grading queue."""
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")

    db.update_exam_status(exam_id, "assigned_to_teacher")

    # Notify teacher
    db.create_notification(
        user_id=exam["teacher_id"],
        title="Yeni Anonim Yoxlama Növbəsi",
        message=f"{exam['course_code']} fənni üzrə {exam['exam_type']} imtahanının anonim vərəqləri yoxlama növbənizə göndərildi.",
        type_str="assignment"
    )

    return {
        "success": True,
        "status": "assigned_to_teacher",
        "message": "İmtahan vərəqləri anonim şəkildə müəllimin növbəsinə göndərildi."
    }


@app.post("/api/tutor/exams/{exam_id}/reveal", tags=["Tutor Workflow"])
def reveal_and_distribute(
    exam_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Tutor reviews submitted grades, reveals student mappings, and pushes
    the final scores to each student's personal cabinet & notifications.
    """
    try:
        res = db.reveal_and_distribute_exam_grades(exam_id, user["id"])
        return {
            "success": True,
            "data": res,
            "message": f"Nəticələr uğurla açıldı və {res['distributed_students_count']} tələbənin şəxsi kabinetinə çatdırıldı."
        }
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@app.get("/api/tutor/exams/{exam_id}/analytics", tags=["Tutor Workflow"])
def get_bias_analytics(
    exam_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Returns post-reveal Fairness & Bias Analytics comparing blind rubric scores
    against prior participation impression notes.
    """
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")

    analytics = db.get_exam_fairness_analytics(exam_id)
    return {
        "exam": exam,
        "analytics": analytics
    }


# ---------------- TEACHER (ANONYMOUS GRADING) ENDPOINTS ----------------

@app.get("/api/teacher/queue", tags=["Teacher Workflow"])
def get_teacher_grading_queue(user: Dict[str, Any] = Depends(require_role(ROLES["TEACHER"]))):
    """
    Returns submissions assigned to the teacher.
    CRITICAL: Student names, student emails, and student IDs are STRICTLY OMITTED.
    Teacher sees only anonymous codes (ANON-XXXX).
    """
    queue = db.list_submissions_for_teacher(user["id"])
    return {
        "count": len(queue),
        "queue": queue
    }


@app.get("/api/teacher/submissions/{submission_id}", tags=["Teacher Workflow"])
def get_teacher_single_submission(
    submission_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TEACHER"]))
):
    sub = db.get_single_anonymous_submission_for_teacher(user["id"], submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Anonim vərəq tapılmadı və ya sizə aid deyil.")
    return sub


@app.post("/api/teacher/submissions/{submission_id}/grade", tags=["Teacher Workflow"])
def submit_rubric_grade(
    submission_id: int,
    req: SubmitGradeRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TEACHER"]))
):
    """
    Teacher evaluates the anonymous sheet based on weighted rubric criteria,
    adds feedback, and returns the graded sheet to the tutor queue.
    """
    sub = db.get_single_anonymous_submission_for_teacher(user["id"], submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Anonim vərəq tapılmadı və ya bu müəllimə təyin edilməyib.")

    criteria_list = [c.dict() for c in req.criteria_scores]
    res = db.save_or_update_evaluation(
        submission_id=submission_id,
        teacher_id=user["id"],
        criteria_scores=criteria_list,
        feedback=req.feedback or ""
    )

    return {
        "success": True,
        "evaluation": res,
        "message": f"{sub['anonymous_code']} kodlu vərəq üzrə qiymətləndirmə uğurla qeydə alındı ({res['total_score']} bal)."
    }


# ---------------- STUDENT PERSONAL CABINET ----------------

@app.get("/api/student/grades", tags=["Student Cabinet"])
def get_student_grades(user: Dict[str, Any] = Depends(require_role(ROLES["STUDENT"]))):
    """
    Student views ONLY their own enrolled courses, Midterm & Final exam grades,
    rubric criteria breakdown, and feedback.
    Strictly isolated from other students.
    """
    return db.get_student_grades_and_courses(user["id"])


# ---------------- NOTIFICATIONS ----------------

@app.get("/api/notifications", tags=["Notifications"])
def get_notifications(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    return db.get_user_notifications(user["id"])


@app.post("/api/notifications/{notification_id}/read", tags=["Notifications"])
def mark_read(notification_id: int, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    db.mark_notification_as_read(notification_id, user["id"])
    return {"success": True}


@app.post("/api/notifications/read-all", tags=["Notifications"])
def mark_all_read(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    db.mark_all_notifications_read(user["id"])
    return {"success": True}


# ---------------- STATIC FILES & PWA ----------------

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/uploads/{file_name}")
def download_uploaded_file(file_name: str, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    """Safe download / preview of exam files."""
    file_path = UPLOAD_DIR / file_name
    if not file_path.exists():
        # Check samples folder
        file_path = UPLOAD_DIR / "samples" / file_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Fayl tapılmadı.")
    return FileResponse(file_path, filename=file_name)


@app.get("/")
def serve_index():
    index_file = STATIC_DIR / "index.html"
    return FileResponse(index_file)


@app.get("/manifest.json")
def serve_manifest():
    manifest_file = STATIC_DIR / "manifest.json"
    return FileResponse(manifest_file, media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    sw_file = STATIC_DIR / "sw.js"
    return FileResponse(sw_file, media_type="application/javascript")
