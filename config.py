"""
Application configuration for BlindGrade AZ.
Supports cloud deployment (Render, Railway, Fly.io, etc.)
with environment-driven PORT and HOST bindings.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR / "samples", exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8000))

DB_PATH = DATA_DIR / "blindgrade.db"
SECRET_KEY = os.environ.get("BLINDGRADE_SECRET_KEY", "blindgrade-az-super-secret-key-2026")
TOKEN_EXPIRY_HOURS = 48

ROLES = {
    "TUTOR": "tutor",
    "TEACHER": "teacher",
    "STUDENT": "student",
}

ROLE_LABELS_AZ = {
    "tutor": "Tyutor (İmtahan Koordinatoru)",
    "teacher": "Müəllim (Anonim Yoxlayıcı)",
    "student": "Tələbə",
}

EXAM_TYPES = ["Midterm", "Final"]
STATUS_LABELS_AZ = {
    "draft": "Qaralama",
    "assigned_to_teacher": "Müəllimə göndərilib (Yoxlama gözləyir)",
    "grading_in_progress": "Yoxlama prosesindədir",
    "graded": "Yoxlanılıb (Təsdiq gözləyir)",
    "revealed_and_distributed": "Açılıb və Tələbələrə Çatdırılıb",
}
