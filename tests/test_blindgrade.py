"""
Comprehensive automated unit and workflow test suite for BlindGrade AZ.
Covers:
- Password hashing (PBKDF2-HMAC-SHA256) and tamper-evident tokens
- Anonymous code generation and data masking for teachers
- Database models, course/exam creation, and submissions
- End-to-end university workflow:
  1. Tutor uploads exam sheets and generates anonymous codes
  2. Teacher evaluates strictly anonymous submissions using weighted rubric
  3. Tutor locks and triggers post-reveal distribution to students
  4. Student receives personal cabinet grades and notifications
- Strict authorization and access isolation (rejection of unauthorized access)
- Fairness & Bias Analytics calculations
"""
import os
import unittest
import json
from pathlib import Path

import config
import auth
import anonymizer
import database as db
import main

# Use a clean test database file in DATA_DIR
TEST_DB_PATH = config.DATA_DIR / "test_suite_blindgrade.db"
config.DB_PATH = TEST_DB_PATH
db.DB_PATH = TEST_DB_PATH


def setUpModule():
    if TEST_DB_PATH.exists():
        try:
            os.remove(TEST_DB_PATH)
        except OSError:
            pass
    db.init_db()
    db.seed_initial_data()


def tearDownModule():
    if TEST_DB_PATH.exists():
        try:
            os.remove(TEST_DB_PATH)
        except OSError:
            pass


class TestBlindGradeAuth(unittest.TestCase):
    def test_password_hashing_and_verification(self):
        password = "elekber123499*"
        hashed = auth.hash_password(password)

        self.assertIn("$", hashed)
        self.assertTrue(auth.verify_password(password, hashed))
        self.assertFalse(auth.verify_password("wrong_password", hashed))
        self.assertFalse(auth.verify_password("", hashed))

    def test_session_token_generation_and_validation(self):
        user_id = 42
        role = "student"
        token = auth.generate_session_token(user_id, role)

        payload = auth.parse_and_validate_token(token)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["user_id"], user_id)
        self.assertEqual(payload["role"], role)

        # Tampered token test
        tampered = token[:-4] + "abcd"
        self.assertIsNone(auth.parse_and_validate_token(tampered))


class TestBlindGradeAnonymizer(unittest.TestCase):
    def test_generate_anonymous_code(self):
        codes = set()
        for _ in range(50):
            code = anonymizer.generate_anonymous_code(codes)
            self.assertTrue(code.startswith("ANON-"))
            self.assertEqual(len(code), 9)
            self.assertNotIn(code, codes)
            codes.add(code)

    def test_mask_submission_for_teacher(self):
        raw_submission = {
            "id": 1,
            "submission_id": 1,
            "exam_id": 10,
            "student_id": 999,
            "student_name": "Ələkbər Sadıqov",
            "student_email": "ku312313@univer.edu.az",
            "anonymous_code": "ANON-7K2M",
            "file_name": "solution.pdf",
            "file_path": "/uploads/solution.pdf",
            "total_score": 92.0
        }

        masked = anonymizer.mask_submission_for_teacher(raw_submission)
        self.assertNotIn("student_id", masked)
        self.assertNotIn("student_name", masked)
        self.assertNotIn("student_email", masked)
        self.assertEqual(masked["anonymous_code"], "ANON-7K2M")
        self.assertEqual(masked["file_name"], "solution.pdf")

    def test_compute_fairness_analytics(self):
        sample_data = [
            {
                "student_name": "Ələkbər Sadıqov",
                "anonymous_code": "ANON-1111",
                "activity_tag": "Sakit / Az iştirak edən",
                "prior_impression_score": 60.0,
                "total_score": 95.0,
            },
            {
                "student_name": "Aytac Həsənova",
                "anonymous_code": "ANON-2222",
                "activity_tag": "Sakit / Az iştirak edən",
                "prior_impression_score": 65.0,
                "total_score": 85.0,
            },
            {
                "student_name": "Kamran Vəliyev",
                "anonymous_code": "ANON-3333",
                "activity_tag": "Fəal / Çox danışan",
                "prior_impression_score": 90.0,
                "total_score": 75.0,
            }
        ]

        analytics = anonymizer.compute_fairness_analytics(sample_data)
        self.assertEqual(analytics["total_graded"], 3)
        self.assertEqual(analytics["quiet_students_count"], 2)
        self.assertEqual(analytics["outspoken_students_count"], 1)
        self.assertEqual(analytics["quiet_avg_blind_score"], 90.0)
        self.assertEqual(analytics["quiet_avg_prior_impression"], 62.5)
        self.assertGreater(analytics["quiet_boost_points"], 0)
        self.assertIn("sakit olan tələbələr", analytics["key_insight_az"])


class TestBlindGradeDatabaseAndWorkflow(unittest.TestCase):
    def test_seed_and_demo_accounts_integrity(self):
        # Check Tutor exists
        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        self.assertIsNotNone(tutor)
        self.assertEqual(tutor["role"], "tutor")

        # Check Teacher exists
        teacher = db.get_user_by_email("muellim@univer.edu.az")
        self.assertIsNotNone(teacher)
        self.assertEqual(teacher["role"], "teacher")

        # Check student account (ku312313@univer.edu.az / elekber123499*)
        student = db.get_user_by_email("ku312313@univer.edu.az")
        self.assertIsNotNone(student)
        self.assertEqual(student["role"], "student")
        self.assertTrue(auth.verify_password("elekber123499*", student["password_hash"]))

        # Check courses and exams seeded
        courses = db.list_courses()
        self.assertGreaterEqual(len(courses), 2)

        exams = db.list_exams()
        self.assertGreaterEqual(len(exams), 2)

    def test_full_exam_workflow_and_distribution(self):
        # 1. Create a dedicated tutor, teacher, and student
        tutor_id = db.create_user("workflow_tutor@univer.edu.az", "pass123*", "Tyutor Nərmin", "tutor")
        teacher_id = db.create_user("workflow_teacher@univer.edu.az", "pass123*", "Müəllim Cəmil", "teacher")
        student_id = db.create_user("workflow_student@univer.edu.az", "pass123*", "Tələbə Elvin", "student")

        # 2. Tutor creates course and Midterm exam
        course_id = db.create_course("CS105", "Kompüter Şəbəkələri", "2026 Payız", tutor_id, teacher_id)
        rubric = [
            {"name": "OSI Modeli və Protokollar", "max_points": 50, "description": "L1-L7 səviyyə analizi"},
            {"name": "IP Ünvanlama və Subnetting", "max_points": 50, "description": "CIDR maskalama"}
        ]
        exam_id = db.create_exam(course_id, "CS105 Aralıq İmtahanı", "Midterm", 100.0, rubric)

        # 3. Tutor uploads student exam sheet -> anon code assigned
        sub = db.create_submission(
            exam_id=exam_id,
            student_id=student_id,
            file_name="cs105_elvin.pdf",
            file_path=str(config.UPLOAD_DIR / "cs105_elvin.pdf"),
            file_type="pdf",
            content_preview="Subnetting və TCP 3-way handshake həlləri"
        )
        self.assertTrue(sub["anonymous_code"].startswith("ANON-"))

        # 4. Teacher views queue -> strictly anonymous, no student identity
        db.update_exam_status(exam_id, "assigned_to_teacher")
        queue = db.list_submissions_for_teacher(teacher_id, exam_id=exam_id)
        self.assertEqual(len(queue), 1)
        first_item = queue[0]
        self.assertNotIn("student_id", first_item)
        self.assertNotIn("student_name", first_item)
        self.assertNotIn("student_email", first_item)
        self.assertEqual(first_item["anonymous_code"], sub["anonymous_code"])

        # 5. Teacher grades submission using rubric
        eval_result = db.save_or_update_evaluation(
            submission_id=sub["id"],
            teacher_id=teacher_id,
            criteria_scores=[
                {"name": "OSI Modeli və Protokollar", "max_points": 50, "points": 48},
                {"name": "IP Ünvanlama və Subnetting", "max_points": 50, "points": 46}
            ],
            feedback="Subnetting hesablamaları son dərəcə dəqiqdir."
        )
        self.assertEqual(eval_result["total_score"], 94.0)

        # 6. Prior to reveal, student views cabinet: score must be HIDDEN (null)
        student_cabinet = db.get_student_grades_and_courses(student_id)
        student_course = next((c for c in student_cabinet["courses"] if c["course_id"] == course_id), None)
        self.assertIsNotNone(student_course)
        self.assertIsNone(student_course["midterm"]["total_score"])
        self.assertFalse(student_course["midterm"]["is_revealed"])

        # 7. Tutor triggers reveal and distribution
        dist_res = db.reveal_and_distribute_exam_grades(exam_id, tutor_id)
        self.assertEqual(dist_res["status"], "revealed_and_distributed")
        self.assertEqual(dist_res["distributed_students_count"], 1)

        # 8. Post-reveal: student views cabinet, score is now 94.0 and notification is present!
        student_cabinet_after = db.get_student_grades_and_courses(student_id)
        updated_course = next((c for c in student_cabinet_after["courses"] if c["course_id"] == course_id), None)
        self.assertTrue(updated_course["midterm"]["is_revealed"])
        self.assertEqual(updated_course["midterm"]["total_score"], 94.0)
        self.assertEqual(len(updated_course["midterm"]["criteria_scores"]), 2)

        # Check notification delivered to student
        notifications = db.get_user_notifications(student_id)
        self.assertGreaterEqual(len(notifications), 1)
        self.assertIn("Yeni İmtahan Nəticəsi: CS105", notifications[0]["title"])
        self.assertIn("94.0", notifications[0]["message"])

    def test_strict_isolation_between_students(self):
        # Student A must NEVER see Student B's grades
        s_a = db.get_user_by_email("ku312313@univer.edu.az")
        s_b = db.get_user_by_email("aytac.h@univer.edu.az")

        cabinet_a = db.get_student_grades_and_courses(s_a["id"])
        cabinet_b = db.get_student_grades_and_courses(s_b["id"])

        self.assertEqual(cabinet_a["student_id"], s_a["id"])
        self.assertEqual(cabinet_b["student_id"], s_b["id"])
        self.assertNotEqual(cabinet_a["student_id"], cabinet_b["student_id"])

        # Check that anonymous codes are never exposed to students
        for course in cabinet_a["courses"]:
            if course.get("midterm"):
                self.assertNotIn("anonymous_code", course["midterm"])
            if course.get("final"):
                self.assertNotIn("anonymous_code", course["final"])


class TestBlindGradeAPI(unittest.TestCase):
    def test_demo_accounts_api(self):
        accounts = main.get_demo_accounts()
        self.assertIsInstance(accounts, list)
        self.assertGreaterEqual(len(accounts), 3)

        emails = [a["email"] for a in accounts]
        self.assertIn("tyutor@univer.edu.az", emails)
        self.assertIn("muellim@univer.edu.az", emails)
        self.assertIn("ku312313@univer.edu.az", emails)

    def test_auth_login_api(self):
        # Valid login
        req = main.UserLoginRequest(email="ku312313@univer.edu.az", password="elekber123499*")
        res = main.login(req)
        self.assertTrue(res["success"])
        self.assertIn("token", res)
        self.assertEqual(res["user"]["email"], "ku312313@univer.edu.az")

        # Invalid password
        bad_req = main.UserLoginRequest(email="ku312313@univer.edu.az", password="wrong_pass_test")
        with self.assertRaises(main.HTTPException) as cm:
            main.login(bad_req)
        self.assertEqual(cm.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
