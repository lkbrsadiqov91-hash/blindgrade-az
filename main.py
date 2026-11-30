"""
BlindGrade AZ - Multi-role University Exam, Course, and Grade Portal.
Main FastAPI server implementation with Group Course Management
and Mandatory First-Login Password Change.
"""
import os
import json
from typing import Optional, List, Dict, Any
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import (
    STATIC_DIR, UPLOAD_DIR, ROLES, ROLE_LABELS_AZ, STATUS_LABELS_AZ, EXAM_TYPES,
    TOKEN_EXPIRY_HOURS
)
from auth import (
    hash_password, verify_password, generate_session_token,
    get_current_user_from_header, require_role
)
import database as db
import pdf_builder

app = FastAPI(
    title="BlindGrade AZ API",
    description="Qarabağ Universiteti üçün Qrup Tədris İdarəetməsi, Anonim Rubrik Qiymətləndirmə və Şəxsi Tələbə Portalı",
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR / "samples", exist_ok=True)
    os.makedirs(UPLOAD_DIR / "courses", exist_ok=True)
    db.init_db()
    db.seed_initial_data()


# ---------------- SCHEMAS ----------------

class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=2)
    role: str = Field(..., pattern="^(tutor|teacher|student)$")
    department: Optional[str] = "Kompüter Elmləri və Mühəndisliyi"
    group_id: Optional[int] = None


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str


class ChangePasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)


class StudentGroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    faculty: Optional[str] = "Kompüter Elmləri və İnformasiya Texnologiyaları"


class ProvisionStudentRequest(BaseModel):
    email: str = Field(..., min_length=3)
    full_name: str = Field(..., min_length=2)
    group_id: int
    initial_password: str = Field(..., min_length=6)
    department: Optional[str] = "Kompüter Mühəndisliyi"


class CourseCreateRequest(BaseModel):
    code: str
    title: str
    semester: str
    teacher_id: int
    group_id: Optional[int] = None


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


class AttendanceUpdateRequest(BaseModel):
    student_id: int
    absent_hours: int = Field(..., ge=0)
    total_hours: Optional[int] = Field(60, ge=1)
    absence_limit_hours: Optional[int] = Field(15, ge=1)
    notes: Optional[str] = ""


# ---------------- AUTH & USER ENDPOINTS ----------------

@app.post("/api/auth/register", tags=["Authentication"])
def register(req: UserRegisterRequest, response: Response = None):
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
        department=req.department or "Kompüter Elmləri",
        group_id=req.group_id,
        must_change_password=False
    )

    user = db.get_user_by_id(user_id)
    token = generate_session_token(user_id, req.role)

    # Set auth cookie for seamless in-browser PDF/file viewing
    if response is not None:
        response.set_cookie(
            key="blindgrade_token",
            value=token,
            httponly=True,
            samesite="lax",
            max_age=TOKEN_EXPIRY_HOURS * 3600
        )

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
        "must_change_password": False,
        "role_label_az": ROLE_LABELS_AZ.get(req.role, req.role)
    }


@app.post("/api/auth/login", tags=["Authentication"])
def login(req: UserLoginRequest, response: Response = None):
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
    must_change = bool(user_record.get("must_change_password", 0))

    # Set auth cookie for seamless in-browser PDF/file viewing
    if response is not None:
        response.set_cookie(
            key="blindgrade_token",
            value=token,
            httponly=True,
            samesite="lax",
            max_age=TOKEN_EXPIRY_HOURS * 3600
        )

    return {
        "success": True,
        "token": token,
        "user": user,
        "must_change_password": must_change,
        "role_label_az": ROLE_LABELS_AZ.get(user["role"], user["role"])
    }


@app.post("/api/auth/change-initial-password", tags=["Authentication"])
def change_initial_password(
    req: ChangePasswordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    """
    Mandatory password change for newly provisioned students (and teachers).
    Sets the new personal password and clears must_change_password flag.
    """
    if req.new_password != req.confirm_password:
        raise HTTPException(
            status_code=400,
            detail="Daxil edilən yeni şifrələr bir-biri ilə eyni deyil."
        )

    if len(req.new_password.strip()) < 6:
        raise HTTPException(
            status_code=400,
            detail="Şifrə ən azı 6 simvoldan ibarət olmalıdır."
        )

    db.update_user_password(current_user["id"], req.new_password.strip())
    updated_user = db.get_user_by_id(current_user["id"])

    # Notification
    db.create_notification(
        user_id=current_user["id"],
        title="Şifrəniz Uğurla Yeniləndi",
        message="Şəxsi şifrəniz təhlükəsiz şəkildə dəyişdirildi. Şəxsi təhsil kabinetinizə tam giriş aktivdir.",
        type_str="system"
    )

    return {
        "success": True,
        "user": updated_user,
        "must_change_password": False,
        "message": "Şifrəniz uğurla yeniləndi! Şəxsi tələbə kabinetinizə yönləndirilirsiniz."
    }


@app.get("/api/auth/me", tags=["Authentication"])
def get_current_user_profile(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    unread_notifications = [
        n for n in db.get_user_notifications(user["id"]) if not n["is_read"]
    ]
    return {
        "user": user,
        "must_change_password": bool(user.get("must_change_password", 0)),
        "role_label_az": ROLE_LABELS_AZ.get(user["role"], user["role"]),
        "unread_notifications_count": len(unread_notifications)
    }


@app.post("/api/auth/logout", tags=["Authentication"])
def logout(response: Response = None, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    if response is not None:
        response.delete_cookie(key="blindgrade_token")
    return {"success": True, "message": "Sistemdən uğurla çıxış edildi."}


@app.get("/api/demo-accounts", tags=["Authentication"])
def get_demo_accounts():
    """Return sample university accounts for rapid testing in Azerbaijani."""
    return [
        {
            "role": "student",
            "role_title_az": "⚡ İlk Giriş & Şifrə Dəyişmə Testi",
            "name": "Murad Hüseynov (Qrup-101)",
            "email": "telebe.yeni@univer.edu.az",
            "password": "start1234*",
            "must_change_password": True,
            "badge_az": "İlkin Şifrə (Dəyişmə Tələb Olunur)",
            "description_az": "Tyutor tərəfindən açılmış yeni hesab. İlk girişdə şifrənin məcburi dəyişdirilməsi tələb olunur."
        },
        {
            "role": "student",
            "role_title_az": "Tələbə Şəxsi Kabineti",
            "name": "Ələkbər Sadıqov (Qrup-101)",
            "email": "ku312313@univer.edu.az",
            "password": "elekber123499*",
            "must_change_password": False,
            "badge_az": "Şəxsi Kabinet",
            "description_az": "Qrup-101-in bütün fənlərini, Midterm və Final ballarını, rubrik meyarlarını görür."
        },
        {
            "role": "tutor",
            "role_title_az": "Tyutor (Qrup & İmtahan Koordinatoru)",
            "name": "Leyla Məmmədova",
            "email": "tyutor@univer.edu.az",
            "password": "tyutor123*",
            "must_change_password": False,
            "badge_az": "Koordinator",
            "description_az": "Qrupları və fənləri yaradır, tələbələrə ilkin hesab açır, vərəqləri anonimləşdirir və nəticələri tələbələrə çatdırır."
        },
        {
            "role": "teacher",
            "role_title_az": "Müəllim (Anonim Yoxlayıcı)",
            "name": "Prof. Dr. Rəşad Əliyev",
            "email": "muellim@univer.edu.az",
            "password": "muellim123*",
            "must_change_password": False,
            "badge_az": "Anonim Yoxlayıcı",
            "description_az": "Tələbə adlarını heç vaxt görmür; yalnız ANON-XXXX kodlu vərəqləri rubriklə yoxlayır."
        }
    ]


# ---------------- STUDENT GROUPS & PROVISIONING (TYUTOR) ----------------

@app.get("/api/groups", tags=["Student Groups"])
def list_student_groups(user: Dict[str, Any] = Depends(get_current_user_from_header)):
    return db.list_student_groups()


@app.post("/api/groups", tags=["Student Groups"])
def create_student_group(
    req: StudentGroupCreateRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """Tutor creates a new academic group (e.g. Qrup-101)."""
    try:
        gid = db.create_student_group(req.name, req.faculty or "Kompüter Elmləri")
        return {"success": True, "group_id": gid, "message": f"{req.name} qrupu uğurla yaradıldı."}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Bu adda qrup artıq mövcuddur ({str(e)}).")


@app.get("/api/groups/{group_id}/students", tags=["Student Groups"])
def get_group_students(
    group_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    group = db.get_student_group_by_id(group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Qrup tapılmadı.")
    students = db.list_students_by_group(group_id)
    return {
        "group": group,
        "students": students,
        "total_count": len(students)
    }


@app.post("/api/tutor/provision-student", tags=["Tutor Provisioning"])
def provision_student_account(
    req: ProvisionStudentRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Tutor creates a student account and assigns an initial password.
    Account is marked with must_change_password=True so the student is prompted on first login.
    """
    existing = db.get_user_by_email(req.email)
    if existing:
        raise HTTPException(status_code=400, detail="Bu e-poçt ünvanı ilə artıq istifadəçi mövcuddur.")

    group = db.get_student_group_by_id(req.group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Təyin olunan qrup tapılmadı.")

    student_id = db.create_user(
        email=req.email,
        password_raw=req.initial_password,
        full_name=req.full_name,
        role="student",
        department=req.department or group["faculty"],
        group_id=req.group_id,
        must_change_password=True,
        initial_password=req.initial_password
    )

    db.create_notification(
        user_id=student_id,
        title="Şəxsi Hesabınız Yaradıldı",
        message=(
            f"Hörmətli {req.full_name}, {group['name']} üzrə şəxsi tələbə kabinetiniz açıldı. "
            f"Tyutor tərəfindən təyin edilmiş ilkin şifrə ilə daxil olaraq ilk girişdə öz yeni şəxsi şifrənizi təyin edin."
        ),
        type_str="system"
    )

    created_student = db.get_user_by_id(student_id)
    return {
        "success": True,
        "student": created_student,
        "message": f"{req.full_name} üçün şəxsi hesab və ilkin şifrə uğurla təyin edildi ({group['name']})."
    }


# ---------------- COURSE & EXAM MANAGEMENT ----------------

@app.get("/api/courses", tags=["Courses"])
def list_courses(
    group_id: Optional[int] = None,
    user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    return db.list_courses(user_id=user["id"], role=user["role"], group_id=group_id)


@app.post("/api/courses", tags=["Courses"])
def create_course(
    req: CourseCreateRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """Tutor adds a subject to a specific student group."""
    cid = db.create_course(
        code=req.code,
        title=req.title,
        semester=req.semester,
        tutor_id=user["id"],
        teacher_id=req.teacher_id,
        group_id=req.group_id
    )
    return {"success": True, "course_id": cid}


@app.get("/api/teachers-list", tags=["Courses"])
def list_teachers(user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))):
    return db.list_users_by_role("teacher")


@app.get("/api/students-list", tags=["Courses"])
def list_students(
    group_id: Optional[int] = None,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    if group_id:
        return db.list_students_by_group(group_id)
    return db.list_users_by_role("student")


@app.get("/api/exams", tags=["Exams"])
def list_exams(course_id: Optional[int] = None, user: Dict[str, Any] = Depends(get_current_user_from_header)):
    exams = db.list_exams(course_id=course_id)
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


def extract_upload_content(uploaded_file) -> bytes:
    """Safely extract bytes from UploadFile without blocking event loops."""
    if hasattr(uploaded_file, "file") and hasattr(uploaded_file.file, "read"):
        try:
            uploaded_file.file.seek(0)
        except Exception:
            pass
        return uploaded_file.file.read()
    if hasattr(uploaded_file, "read"):
        data = uploaded_file.read()
        return data if isinstance(data, bytes) else b""
    return b""


@app.post("/api/exams/{exam_id}/upload-submission", tags=["Tutor Workflow"])
def upload_student_exam_sheet(
    exam_id: int,
    student_id: int = Form(...),
    preview_notes: Optional[str] = Form(""),
    page_count: Optional[int] = Form(None),
    file: Optional[UploadFile] = File(None),
    files: Optional[List[UploadFile]] = File(None),
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Upload student exam sheet:
    - Single file (PDF or image)
    - OR Multi-page image-to-PDF builder (.png, .jpg, .jpeg, .webp) with varying page counts
      (e.g., 6 pages or 9 pages with extra sheets), ordering, and automatic PDF merging.
    """
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")

    student = db.get_user_by_id(student_id)
    if not student or student["role"] != "student":
        raise HTTPException(status_code=400, detail="Qeyd olunan tələbə mövcud deyil.")

    filename = f"Exam_{exam_id}_Student_{student_id}.pdf"
    target_path = UPLOAD_DIR / filename
    actual_pages = 1

    uploaded_files = []
    if files:
        uploaded_files = [f for f in files if f and f.filename]
    if not uploaded_files and file and file.filename:
        uploaded_files = [file]

    image_exts = (".png", ".jpg", ".jpeg", ".webp")

    if uploaded_files:
        is_all_images = all(f.filename.lower().endswith(image_exts) for f in uploaded_files)
        if len(uploaded_files) > 1 or is_all_images:
            image_bytes_list = []
            for f in uploaded_files:
                b = extract_upload_content(f)
                image_bytes_list.append(b)

            merged_count = pdf_builder.build_pdf_from_images(image_bytes_list, target_path)
            actual_pages = page_count if (page_count and page_count > 0) else merged_count
            file_ext = "pdf"
        else:
            first_f = uploaded_files[0]
            ext = first_f.filename.split(".")[-1].lower()
            content = extract_upload_content(first_f)
            with open(target_path, "wb") as f:
                f.write(content)
            file_ext = ext
            actual_pages = page_count or 1
    else:
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(
                f"=== QARABAĞ UNİVERSİTETİ RƏQƏMSAL İMTAHAN VƏRƏQİ ===\n"
                f"İmtahan: {exam['title']} ({exam['exam_type']})\n"
                f"Fənn Kodu: {exam['course_code']}\n"
                f"Tələbənin Həlli:\n{preview_notes or 'İmtahan suallarının ətraflı cavabları və kod həlləri.'}\n"
            )
        file_ext = "pdf"
        actual_pages = page_count or 1

    try:
        sub = db.create_submission(
            exam_id=exam_id,
            student_id=student_id,
            file_name=filename,
            file_path=str(target_path),
            file_type=file_ext,
            content_preview=preview_notes or f"Rəqəmsal imtahan vərəqi ({actual_pages} səhifə)",
            page_count=actual_pages
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Bu tələbə artıq bu imtahan üzrə vərəq təqdim edib ({str(e)})."
        )

    return {
        "success": True,
        "submission": sub,
        "page_count": actual_pages,
        "message": f"İmtahan vərəqi ({actual_pages} səhifə) uğurla yükləndi və anonim kod təyin edildi: {sub['anonymous_code']}"
    }


@app.post("/api/exams/{exam_id}/upload-multipage-submission", tags=["Tutor Workflow"])
def upload_multipage_submission_alias(
    exam_id: int,
    student_id: int = Form(...),
    preview_notes: Optional[str] = Form(""),
    page_count: Optional[int] = Form(None),
    files: List[UploadFile] = File(...),
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """Direct multi-page image builder endpoint."""
    return upload_student_exam_sheet(
        exam_id=exam_id,
        student_id=student_id,
        preview_notes=preview_notes,
        page_count=page_count,
        file=None,
        files=files,
        user=user
    )


@app.post("/api/exams/{exam_id}/assign-to-teacher", tags=["Tutor Workflow"])
def assign_exam_to_teacher(
    exam_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    exam = db.get_exam_by_id(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı.")

    db.update_exam_status(exam_id, "assigned_to_teacher")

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
    Student views ALL subjects belonging to their group, along with
    their Midterm & Final scores, rubric breakdown, and feedback.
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


def detect_media_type(file_path: Path, file_name: str) -> str:
    """Helper to detect appropriate media type for PDFs, images, office docs, and video."""
    lower = file_name.lower()
    if lower.endswith(".pdf"):
        try:
            with open(file_path, "rb") as f:
                header = f.read(5)
            return "application/pdf" if header.startswith(b"%PDF") else "text/plain; charset=utf-8"
        except Exception:
            return "application/pdf"
    elif lower.endswith(".png"):
        return "image/png"
    elif lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    elif lower.endswith(".webp"):
        return "image/webp"
    elif lower.endswith((".txt", ".md")):
        return "text/plain; charset=utf-8"
    elif lower.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif lower.endswith(".doc"):
        return "application/msword"
    elif lower.endswith(".pptx"):
        return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    elif lower.endswith(".ppt"):
        return "application/vnd.ms-powerpoint"
    elif lower.endswith((".mp4", ".webm", ".mov")):
        return "video/mp4"
    return "application/octet-stream"


@app.get("/uploads/{file_name}")
def download_uploaded_file(
    file_name: str,
    user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    """
    Authenticated inline preview / download of exam sheets and course materials.
    Accepts Bearer token in Authorization header OR in ?token= query parameter.
    Serves with inline Content-Disposition and protects blind-grading anonymity.
    """
    safe_name = Path(file_name).name
    if not safe_name:
        raise HTTPException(status_code=400, detail="Etibarsız fayl adı.")

    file_path = UPLOAD_DIR / safe_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "samples" / safe_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "courses" / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Fayl tapılmadı.")

    sub = db.get_submission_by_filename(safe_name)
    user_role = user.get("role")
    client_filename = safe_name

    if sub:
        if user_role == ROLES["TEACHER"]:
            if sub.get("teacher_id") != user["id"]:
                raise HTTPException(
                    status_code=403,
                    detail="İcazə verilmədi. Bu imtahan vərəqi sizə təyin edilməyib."
                )
            ext = file_path.suffix.lower()
            client_filename = f"{sub['anonymous_code']}{ext if ext else '.pdf'}"
        elif user_role == ROLES["STUDENT"]:
            if sub.get("student_id") != user["id"]:
                raise HTTPException(
                    status_code=403,
                    detail="İcazə verilmədi. Digər tələbənin vərəqinə baxa bilməzsiniz."
                )

    media_type = detect_media_type(file_path, safe_name)
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{client_filename}"'}
    )


@app.get("/api/student/submissions/{submission_id}/sheet", tags=["Student Cabinet"])
def get_student_submission_sheet(
    submission_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["STUDENT"]))
):
    """Student views their own exam sheet if revealed."""
    sub = db.get_submission_by_id(submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="İmtahan vərəqi tapılmadı.")
    if sub.get("student_id") != user["id"]:
        raise HTTPException(status_code=403, detail="İcazə verilmədi. Bu vərəq sizə aid deyil.")
    if sub.get("exam_status") != "revealed_and_distributed":
        raise HTTPException(status_code=403, detail="İmtahan nəticələri hələ rəsmi açıqlanmayıb.")

    file_name = Path(sub["file_name"]).name
    file_path = UPLOAD_DIR / file_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "samples" / file_name
    if not file_path.exists() and sub.get("file_path"):
        cand = Path(sub["file_path"])
        if cand.exists():
            file_path = cand
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="İmtahan vərəqi faylı tapılmadı.")

    media_type = detect_media_type(file_path, file_name)
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{file_name}"'}
    )


# ---------------- BLACKBOARD SUBJECT SECTIONS & ATTENDANCE ----------------

@app.get("/api/courses/{course_id}/sections", tags=["Course Sections"])
def get_course_sections(
    course_id: int,
    user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    """
    Get all sections of a course:
    - Sillabus (Syllabus)
    - Dərslər (Lessons / Lecture Materials)
    - Tapşırıqlar (Assignments)
    - Qayıb Limiti və Davamiyyət (Absence Limit & Attendance)
    """
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.*, tu.full_name as tutor_name, te.full_name as teacher_name, g.name as group_name
        FROM courses c
        JOIN users tu ON c.tutor_id = tu.id
        JOIN users te ON c.teacher_id = te.id
        LEFT JOIN student_groups g ON c.group_id = g.id
        WHERE c.id = ?
    """, (course_id,))
    course = cursor.fetchone()
    conn.close()

    if not course:
        raise HTTPException(status_code=404, detail="Fənn tapılmadı.")

    syllabus = db.list_course_materials(course_id, section="syllabus")
    lessons = db.list_course_materials(course_id, section="lessons")
    assignments = db.list_course_materials(course_id, section="assignments")

    if user["role"] == "student":
        attendance_records = db.get_course_attendance(course_id, student_id=user["id"])
    else:
        attendance_records = db.get_course_attendance(course_id)

    return {
        "course": dict(course),
        "syllabus": syllabus,
        "lessons": lessons,
        "assignments": assignments,
        "attendance": attendance_records
    }


@app.post("/api/courses/{course_id}/materials", tags=["Course Sections"])
def add_course_material(
    course_id: int,
    section: str = Form(..., pattern="^(syllabus|lessons|assignments)$"),
    title: str = Form(..., min_length=2),
    description: Optional[str] = Form(""),
    material_type: str = Form(..., pattern="^(pdf|image|word|powerpoint|video|link)$"),
    link_url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"], ROLES["TEACHER"]))
):
    """Upload material (PDF, image, Word, PPT, video, or link) for a course section."""
    file_name = None
    file_path = None

    if file and file.filename:
        courses_dir = UPLOAD_DIR / "courses"
        courses_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"Course_{course_id}_{Path(file.filename).name}"
        target_path = courses_dir / safe_name
        content = extract_upload_content(file)
        with open(target_path, "wb") as f:
            f.write(content)
        file_name = safe_name
        file_path = str(target_path)

    mat_id = db.create_course_material(
        course_id=course_id,
        section=section,
        title=title,
        description=description or "",
        material_type=material_type,
        file_name=file_name,
        file_path=file_path,
        link_url=link_url
    )

    section_names = {
        "syllabus": "Sillabus",
        "lessons": "Dərslər",
        "assignments": "Tapşırıqlar"
    }

    return {
        "success": True,
        "material_id": mat_id,
        "message": f"Material '{title}' uğurla {section_names.get(section, section)} bölməsinə əlavə edildi."
    }


@app.delete("/api/materials/{material_id}", tags=["Course Sections"])
def delete_course_material(
    material_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"], ROLES["TEACHER"]))
):
    mat = db.get_course_material_by_id(material_id)
    if not mat:
        raise HTTPException(status_code=404, detail="Material tapılmadı.")
    db.delete_course_material(material_id)
    return {"success": True, "message": "Material uğurla silindi."}


@app.get("/api/courses/{course_id}/attendance", tags=["Attendance"])
def get_course_attendance_list(
    course_id: int,
    user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    if user["role"] == "student":
        return db.get_course_attendance(course_id, student_id=user["id"])
    return db.get_course_attendance(course_id)


@app.post("/api/courses/{course_id}/attendance", tags=["Attendance"])
def update_course_attendance(
    course_id: int,
    req: AttendanceUpdateRequest,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"], ROLES["TEACHER"]))
):
    res = db.record_or_update_attendance(
        course_id=course_id,
        student_id=req.student_id,
        absent_hours=req.absent_hours,
        total_hours=req.total_hours or 60,
        absence_limit_hours=req.absence_limit_hours or 15,
        notes=req.notes or ""
    )
    return {
        "success": True,
        "attendance": res,
        "message": f"Davamiyyət uğurla yeniləndi (Cari qayıb: {req.absent_hours} saat, status: {res['status_az']})."
    }


@app.get("/api/teacher/submissions/{submission_id}/sheet", tags=["Teacher Workflow"])
def get_teacher_submission_sheet(
    submission_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TEACHER"]))
):
    """
    Teacher views exam sheet strictly anonymously.
    Enforces that this submission is assigned to this teacher.
    Serves with anonymous filename (e.g. ANON-XXXX.pdf) to protect student identity.
    """
    sub = db.get_single_anonymous_submission_for_teacher(user["id"], submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Anonim vərəq tapılmadı və ya sizə aid deyil.")

    file_name = Path(sub["file_name"]).name
    file_path = UPLOAD_DIR / file_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "samples" / file_name
    if not file_path.exists() and sub.get("file_path"):
        cand = Path(sub["file_path"])
        if cand.exists():
            file_path = cand
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="İmtahan vərəqi faylı tapılmadı.")

    ext = file_path.suffix.lower()
    anon_filename = f"{sub['anonymous_code']}{ext if ext else '.pdf'}"
    media_type = detect_media_type(file_path, anon_filename)

    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{anon_filename}"'}
    )


@app.get("/api/tutor/submissions/{submission_id}/sheet", tags=["Tutor Workflow"])
def get_tutor_submission_sheet(
    submission_id: int,
    user: Dict[str, Any] = Depends(require_role(ROLES["TUTOR"]))
):
    """
    Tutor views student exam sheet.
    Enforces that this submission belongs to an exam/course managed by this tutor.
    """
    sub = db.get_submission_by_id(submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="İmtahan vərəqi tapılmadı.")
    if sub.get("tutor_id") != user["id"]:
        raise HTTPException(status_code=403, detail="İcazə verilmədi. Bu imtahan vərəqi sizin fənninizə aid deyil.")

    file_name = Path(sub["file_name"]).name
    file_path = UPLOAD_DIR / file_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "samples" / file_name
    if not file_path.exists() and sub.get("file_path"):
        cand = Path(sub["file_path"])
        if cand.exists():
            file_path = cand
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="İmtahan vərəqi faylı tapılmadı.")

    media_type = detect_media_type(file_path, file_name)
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{file_name}"'}
    )


@app.get("/api/files/preview/{file_name}", tags=["Files"])
def get_file_preview_data(
    file_name: str,
    user: Dict[str, Any] = Depends(get_current_user_from_header)
):
    """Returns metadata and text preview (if applicable) for the in-app sheet viewer."""
    safe_name = Path(file_name).name
    file_path = UPLOAD_DIR / safe_name
    if not file_path.exists():
        file_path = UPLOAD_DIR / "samples" / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Fayl tapılmadı.")

    is_text = False
    text_content = ""
    try:
        with open(file_path, "rb") as f:
            raw = f.read(8192)
        if not raw.startswith(b"%PDF") and not safe_name.lower().endswith((".png", ".jpg", ".jpeg")):
            is_text = True
            text_content = raw.decode("utf-8", errors="replace")
    except Exception:
        pass

    return {
        "file_name": safe_name,
        "is_text": is_text,
        "text_content": text_content,
        "size_bytes": os.path.getsize(file_path),
        "url": f"/uploads/{safe_name}"
    }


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


if __name__ == "__main__":
    import uvicorn
    from config import HOST, PORT
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)
