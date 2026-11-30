"""
Comprehensive automated unit and workflow test suite for BlindGrade AZ.
Covers:
- Password hashing (PBKDF2-HMAC-SHA256) and tamper-evident tokens
- Anonymous code generation and data masking for teachers
- Database models, course/exam creation, and submissions
- Tutor student group management and group subject provisioning
- Tutor student provisioning with initial password and mandatory first-login password change
- Verification that students see all group subjects in personal cabinet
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


class TestBlindGradeGroupsAndProvisioning(unittest.TestCase):
    def test_group_creation_and_course_assignment(self):
        # Create group
        gid = db.create_student_group("Qrup-999", "İnformasiya Təhlükəsizliyi")
        self.assertIsInstance(gid, int)

        group = db.get_student_group_by_id(gid)
        self.assertEqual(group["name"], "Qrup-999")

        # Tutor creates course assigned to this group
        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        teacher = db.get_user_by_email("muellim@univer.edu.az")

        cid1 = db.create_course("SEC101", "Kriptoqrafiya Əsasları", "2026 Payız", tutor["id"], teacher["id"], group_id=gid)
        cid2 = db.create_course("SEC102", "Şəbəkə Təhlükəsizliyi", "2026 Payız", tutor["id"], teacher["id"], group_id=gid)

        group_courses = db.list_courses(group_id=gid)
        self.assertEqual(len(group_courses), 2)
        course_codes = [c["code"] for c in group_courses]
        self.assertIn("SEC101", course_codes)
        self.assertIn("SEC102", course_codes)

    def test_tutor_provision_student_and_mandatory_first_login_password_change(self):
        # 1. Tutor provisions a student with initial password
        gid = db.create_student_group("Qrup-TEST", "Kompüter Elmləri")
        initial_pwd = "tempPassword2026!"

        student_id = db.create_user(
            email="provisioned_test@univer.edu.az",
            password_raw=initial_pwd,
            full_name="Nicat Quliyev",
            role="student",
            department="Kompüter Elmləri",
            group_id=gid,
            must_change_password=True,
            initial_password=initial_pwd
        )

        # 2. Student logs in with initial password
        login_res = main.login(main.UserLoginRequest(email="provisioned_test@univer.edu.az", password=initial_pwd))
        self.assertTrue(login_res["success"])
        self.assertTrue(login_res["must_change_password"])

        # 3. Student performs mandatory first-login password change
        new_pwd = "MyNewSecretPassword99*"
        change_req = main.ChangePasswordRequest(new_password=new_pwd, confirm_password=new_pwd)
        current_user = {"id": student_id, "role": "student"}
        change_res = main.change_initial_password(change_req, current_user=current_user)

        self.assertTrue(change_res["success"])
        self.assertFalse(change_res["must_change_password"])

        # 4. Old password must no longer work
        with self.assertRaises(main.HTTPException):
            main.login(main.UserLoginRequest(email="provisioned_test@univer.edu.az", password=initial_pwd))

        # 5. New password works and must_change_password is now False
        login_new = main.login(main.UserLoginRequest(email="provisioned_test@univer.edu.az", password=new_pwd))
        self.assertTrue(login_new["success"])
        self.assertFalse(login_new["must_change_password"])

    def test_student_sees_all_group_courses(self):
        # Established student (Ələkbər Sadıqov in Qrup-101)
        student = db.get_user_by_email("ku312313@univer.edu.az")
        cabinet = db.get_student_grades_and_courses(student["id"])

        self.assertEqual(cabinet["group_name"], "Qrup-101")
        # Qrup-101 has MATH101, MATH102, CS101, LANG101
        course_codes = [c["course_code"] for c in cabinet["courses"]]
        self.assertIn("MATH101", course_codes)
        self.assertIn("MATH102", course_codes)
        self.assertIn("CS101", course_codes)
        self.assertIn("LANG101", course_codes)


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
        self.assertFalse(bool(student["must_change_password"]))
        self.assertTrue(auth.verify_password("elekber123499*", student["password_hash"]))

        # Check newly provisioned student (telebe.yeni@univer.edu.az with must_change_password = True)
        new_student = db.get_user_by_email("telebe.yeni@univer.edu.az")
        self.assertIsNotNone(new_student)
        self.assertTrue(bool(new_student["must_change_password"]))
        self.assertEqual(new_student["initial_password"], "start1234*")

        # Check groups seeded
        groups = db.list_student_groups()
        self.assertGreaterEqual(len(groups), 2)
        group_names = [g["name"] for g in groups]
        self.assertIn("Qrup-101", group_names)

    def test_full_exam_workflow_and_distribution(self):
        # 1. Create a dedicated tutor, teacher, and student
        gid = db.create_student_group("Qrup-FLOW", "Kompüter Mühəndisliyi")
        tutor_id = db.create_user("workflow_tutor@univer.edu.az", "pass123*", "Tyutor Nərmin", "tutor")
        teacher_id = db.create_user("workflow_teacher@univer.edu.az", "pass123*", "Müəllim Cəmil", "teacher")
        student_id = db.create_user("workflow_student@univer.edu.az", "pass123*", "Tələbə Elvin", "student", group_id=gid)

        # 2. Tutor creates course and Midterm exam
        course_id = db.create_course("CS105", "Kompüter Şəbəkələri", "2026 Payız", tutor_id, teacher_id, group_id=gid)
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

        for course in cabinet_a["courses"]:
            if course.get("midterm"):
                self.assertNotIn("anonymous_code", course["midterm"])
            if course.get("final"):
                self.assertNotIn("anonymous_code", course["final"])


class TestBlindGradeAPI(unittest.TestCase):
    def test_demo_accounts_api(self):
        accounts = main.get_demo_accounts()
        self.assertIsInstance(accounts, list)
        self.assertGreaterEqual(len(accounts), 4)

        emails = [a["email"] for a in accounts]
        self.assertIn("tyutor@univer.edu.az", emails)
        self.assertIn("muellim@univer.edu.az", emails)
        self.assertIn("ku312313@univer.edu.az", emails)
        self.assertIn("telebe.yeni@univer.edu.az", emails)

    def test_auth_login_api(self):
        # Valid login
        req = main.UserLoginRequest(email="ku312313@univer.edu.az", password="elekber123499*")
        res = main.login(req)
        self.assertTrue(res["success"])
        self.assertIn("token", res)
        self.assertEqual(res["user"]["email"], "ku312313@univer.edu.az")
        self.assertFalse(res["must_change_password"])

        # Newly provisioned student login
        req_new = main.UserLoginRequest(email="telebe.yeni@univer.edu.az", password="start1234*")
        res_new = main.login(req_new)
        self.assertTrue(res_new["success"])
        self.assertTrue(res_new["must_change_password"])

        # Invalid password
        bad_req = main.UserLoginRequest(email="ku312313@univer.edu.az", password="wrong_pass_test")
        with self.assertRaises(main.HTTPException) as cm:
            main.login(bad_req)
        self.assertEqual(cm.exception.status_code, 401)

    def test_authenticated_sheet_viewing_and_privacy_rules(self):
        # 1. Test token extraction from header vs query parameter
        teacher = db.get_user_by_email("muellim@univer.edu.az")
        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        teacher_token = auth.generate_session_token(teacher["id"], teacher["role"])

        # Bearer header
        user_from_header = auth.get_current_user_from_header(authorization=f"Bearer {teacher_token}")
        self.assertEqual(user_from_header["id"], teacher["id"])

        # Query parameter (?token=...)
        user_from_query = auth.get_current_user_from_header(authorization=None, token=teacher_token)
        self.assertEqual(user_from_query["id"], teacher["id"])

        # Cookie (blindgrade_token=...)
        user_from_cookie = auth.get_current_user_from_header(authorization=None, token=None, blindgrade_token=teacher_token)
        self.assertEqual(user_from_cookie["id"], teacher["id"])

        # Missing token raises 401
        with self.assertRaises(main.HTTPException) as ctx:
            auth.get_current_user_from_header(authorization=None, token=None, blindgrade_token=None)
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertIn("Giriş tələb olunur", ctx.exception.detail)

        # 2. Teacher views submissions in their queue
        queue = main.get_teacher_grading_queue(user=teacher)["queue"]
        self.assertGreaterEqual(len(queue), 1)
        first_sub = queue[0]
        sub_id = first_sub["submission_id"]
        anon_code = first_sub["anonymous_code"]
        file_name = first_sub["file_name"]

        # Teacher accesses dedicated anonymous sheet endpoint
        sheet_resp = main.get_teacher_submission_sheet(sub_id, user=teacher)
        self.assertEqual(sheet_resp.status_code, 200)
        # Content-Disposition header must mask file name with anonymous code
        disposition = sheet_resp.headers.get("content-disposition", "")
        self.assertIn(anon_code, disposition)

        # Teacher accesses /uploads/{file_name} directly
        upload_resp = main.download_uploaded_file(file_name, user=teacher)
        self.assertEqual(upload_resp.status_code, 200)
        self.assertIn(anon_code, upload_resp.headers.get("content-disposition", ""))

        # 3. Another teacher cannot access submissions not assigned to them
        other_teacher_id = db.create_user("other_teacher@univer.edu.az", "pass123*", "Müəllim Başqa", "teacher")
        other_teacher = db.get_user_by_id(other_teacher_id)

        with self.assertRaises(main.HTTPException) as ctx_t:
            main.get_teacher_submission_sheet(sub_id, user=other_teacher)
        self.assertEqual(ctx_t.exception.status_code, 404)

        with self.assertRaises(main.HTTPException) as ctx_u:
            main.download_uploaded_file(file_name, user=other_teacher)
        self.assertEqual(ctx_u.exception.status_code, 403)

        # 4. Tutor accesses sheet
        tutor_sheet_resp = main.get_tutor_submission_sheet(sub_id, user=tutor)
        self.assertEqual(tutor_sheet_resp.status_code, 200)
        self.assertIn(file_name, tutor_sheet_resp.headers.get("content-disposition", ""))


class TestBlindGradeMultiPagePdfBuilder(unittest.TestCase):
    """Tests for multi-page image-to-PDF exam sheet builder with varying page counts and fallbacks."""

    def test_multipage_pdf_builder_pillow_6_and_9_pages(self):
        import pdf_builder
        import io
        from PIL import Image

        # 6 pages test
        imgs_6 = []
        for i in range(6):
            im = Image.new("RGB", (300, 400), (250 - i * 15, 240, 220 + i * 5))
            buf = io.BytesIO()
            im.save(buf, format="JPEG")
            imgs_6.append(buf.getvalue())

        out_6 = config.DATA_DIR / "test_out_6pages.pdf"
        cnt_6 = pdf_builder.build_pdf_from_images(imgs_6, out_6)
        self.assertEqual(cnt_6, 6)
        self.assertTrue(out_6.exists())
        self.assertGreater(out_6.stat().st_size, 1000)

        # 9 pages test (with extra sheets)
        imgs_9 = []
        for i in range(9):
            im = Image.new("RGB", (300, 400), (200, 200 + i * 5, 255 - i * 10))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            imgs_9.append(buf.getvalue())

        out_9 = config.DATA_DIR / "test_out_9pages.pdf"
        cnt_9 = pdf_builder.build_pdf_from_images(imgs_9, out_9)
        self.assertEqual(cnt_9, 9)
        self.assertTrue(out_9.exists())
        self.assertGreater(out_9.stat().st_size, 1000)

        # Clean up
        if out_6.exists():
            os.remove(out_6)
        if out_9.exists():
            os.remove(out_9)

    def test_multipage_pdf_builder_pure_python_fallback(self):
        import pdf_builder
        import io
        from PIL import Image

        imgs_6 = []
        for i in range(6):
            im = Image.new("RGB", (250, 350), (240, 240, 240))
            buf = io.BytesIO()
            im.save(buf, format="JPEG")
            imgs_6.append(buf.getvalue())

        out_fb = config.DATA_DIR / "test_out_fallback.pdf"

        # Force pure Python fallback
        orig_pillow = pdf_builder.HAS_PILLOW
        try:
            pdf_builder.HAS_PILLOW = False
            cnt = pdf_builder.build_pdf_from_images(imgs_6, out_fb)
            self.assertEqual(cnt, 6)
            self.assertTrue(out_fb.exists())
            with open(out_fb, "rb") as f:
                header = f.read(5)
            self.assertEqual(header, b"%PDF-")
        finally:
            pdf_builder.HAS_PILLOW = orig_pillow
            if out_fb.exists():
                os.remove(out_fb)

    def test_upload_multipage_submission_workflow(self):
        import asyncio
        from starlette.datastructures import UploadFile as StarletteUploadFile
        import io
        from PIL import Image

        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        student = db.get_user_by_email("aytac.h@univer.edu.az")
        exams = db.list_exams()
        self.assertGreater(len(exams), 0)
        exam_id = exams[0]["id"]

        # Prepare 6 simulated page images
        upload_files = []
        for i in range(6):
            im = Image.new("RGB", (200, 300), (230, 240, 250))
            b = io.BytesIO()
            im.save(b, format="JPEG")
            b.seek(0)
            uf = StarletteUploadFile(filename=f"page_{i+1}.jpg", file=b)
            upload_files.append(uf)

        # Call synchronous endpoint
        try:
            res = main.upload_multipage_submission_alias(
                exam_id=exam_id,
                student_id=student["id"],
                preview_notes="6 səhifəlik imtahan vərəqi həlli",
                page_count=6,
                files=upload_files,
                user=tutor
            )
            self.assertTrue(res["success"])
            self.assertEqual(res["page_count"], 6)
            self.assertTrue(res["submission"]["anonymous_code"].startswith("ANON-"))
        except main.HTTPException as ex:
            self.assertIn("artıq bu imtahan üzrə vərəq təqdim edib", ex.detail)


class TestBlackboardSubjectSectionsAndAttendance(unittest.TestCase):
    """Tests for Blackboard sections: Sillabus, Dərslər, Tapşırıqlar, and Qayıb Limiti."""

    def test_blackboard_sections_retrieval_and_material_types(self):
        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        student = db.get_user_by_email("ku312313@univer.edu.az")
        courses = db.list_courses(user_id=tutor["id"], role="tutor")
        self.assertGreater(len(courses), 0)
        course_id = courses[0]["id"]

        # Add materials of various types: PDF, image, Word, PPT, video, link
        m_pdf = db.create_course_material(
            course_id=course_id,
            section="syllabus",
            title="Sillabus PDF",
            description="PDF formatlı sillabus",
            material_type="pdf",
            file_name="test_syl.pdf"
        )
        self.assertIsInstance(m_pdf, int)

        m_word = db.create_course_material(
            course_id=course_id,
            section="assignments",
            title="Laboratoriya Tapşırığı Word",
            description="Word sənədi",
            material_type="word",
            file_name="lab.docx"
        )
        self.assertIsInstance(m_word, int)

        m_ppt = db.create_course_material(
            course_id=course_id,
            section="lessons",
            title="Mühazirə Slaydları PPTX",
            description="PowerPoint formatlı təqdimat",
            material_type="powerpoint",
            file_name="lecture.pptx"
        )
        self.assertIsInstance(m_ppt, int)

        m_video = db.create_course_material(
            course_id=course_id,
            section="lessons",
            title="Video Mühazirə",
            description="Qraf dərsi videosu",
            material_type="video",
            link_url="https://youtube.com/watch?v=test"
        )
        self.assertIsInstance(m_video, int)

        # Retrieve via API
        sections = main.get_course_sections(course_id, user=student)
        self.assertIn("course", sections)
        self.assertIn("syllabus", sections)
        self.assertIn("lessons", sections)
        self.assertIn("assignments", sections)
        self.assertIn("attendance", sections)

        syllabus_titles = [m["title"] for m in sections["syllabus"]]
        self.assertIn("Sillabus PDF", syllabus_titles)

        lessons_titles = [m["title"] for m in sections["lessons"]]
        self.assertIn("Mühazirə Slaydları PPTX", lessons_titles)
        self.assertIn("Video Mühazirə", lessons_titles)

        assignments_titles = [m["title"] for m in sections["assignments"]]
        self.assertIn("Laboratoriya Tapşırığı Word", assignments_titles)

        # Delete material
        del_res = main.delete_course_material(m_pdf, user=tutor)
        self.assertTrue(del_res["success"])
        self.assertIsNone(db.get_course_material_by_id(m_pdf))

    def test_absence_limit_notifications_az(self):
        """Verify automatic notifications when student approaches (>=75%) or exceeds (>=100%) absence limit."""
        tutor = db.get_user_by_email("tyutor@univer.edu.az")
        student = db.get_user_by_email("telebe.yeni@univer.edu.az")
        courses = db.list_courses(user_id=tutor["id"], role="tutor")
        course_id = courses[0]["id"]

        # Case 1: Normal attendance (4 hours absent out of 15 limit = 26.7%)
        res_norm = db.record_or_update_attendance(
            course_id=course_id,
            student_id=student["id"],
            absent_hours=4,
            total_hours=60,
            absence_limit_hours=15
        )
        self.assertEqual(res_norm["status_az"], "Normal")
        self.assertFalse(res_norm["is_warning"])
        self.assertFalse(res_norm["is_exceeded"])

        # Case 2: Approaching absence limit (12 hours out of 15 limit = 80%)
        res_warn = db.record_or_update_attendance(
            course_id=course_id,
            student_id=student["id"],
            absent_hours=12,
            total_hours=60,
            absence_limit_hours=15
        )
        self.assertEqual(res_warn["status_az"], "Limitə Yaxınlaşır")
        self.assertTrue(res_warn["is_warning"])
        self.assertFalse(res_warn["is_exceeded"])

        # Check notification in Azerbaijani
        notifs = db.get_user_notifications(student["id"])
        warning_notifs = [n for n in notifs if "Qayıb Limitinə Yaxınlaşma" in n["title"]]
        self.assertGreater(len(warning_notifs), 0)
        self.assertIn("qayıb limitinə yaxınlaşırsınız", warning_notifs[0]["message"])

        # Case 3: Exceeding absence limit (16 hours out of 15 limit = 106.7%)
        res_crit = db.record_or_update_attendance(
            course_id=course_id,
            student_id=student["id"],
            absent_hours=16,
            total_hours=60,
            absence_limit_hours=15
        )
        self.assertEqual(res_crit["status_az"], "Qayıb Limiti Aşıldı")
        self.assertTrue(res_crit["is_exceeded"])

        # Check critical notification in Azerbaijani
        notifs_after = db.get_user_notifications(student["id"])
        crit_notifs = [n for n in notifs_after if "Qayıb Limiti Aşıldı" in n["title"]]
        self.assertGreater(len(crit_notifs), 0)
        self.assertIn("qayıb limitini", crit_notifs[0]["message"])
        self.assertIn("aşdınız", crit_notifs[0]["message"])

        # Case 4: No duplicate spam notification for the same exceeded state
        initial_crit_count = len(crit_notifs)
        db.record_or_update_attendance(course_id, student["id"], absent_hours=17, total_hours=60, absence_limit_hours=15)
        notifs_spam_check = db.get_user_notifications(student["id"])
        crit_notifs_after_update = [n for n in notifs_spam_check if "Qayıb Limiti Aşıldı" in n["title"]]
        self.assertEqual(len(crit_notifs_after_update), initial_crit_count)


class TestKarabakhUniversityBrandingAndPwa(unittest.TestCase):
    """Verify Karabakh University logo, emblem, and manifest."""

    def test_karabakh_uni_logo_and_manifest(self):
        # 1. Logo SVG exists and contains Qarabağ Universiteti
        logo_svg = config.STATIC_DIR / "karabakh_uni_logo.svg"
        self.assertTrue(logo_svg.exists())
        content = logo_svg.read_text(encoding="utf-8")
        self.assertIn("QARABAĞ UNİVERSİTETİ", content)

        # 2. Manifest JSON contains university name and Azerbaijani description
        manifest_path = config.STATIC_DIR / "manifest.json"
        self.assertTrue(manifest_path.exists())
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("Qarabağ Universiteti", manifest["name"])
        self.assertIn("Qarabağ Uni", manifest["short_name"])
        self.assertIn("Qarabağ Universiteti", manifest["description"])

        # 3. PWA Icons exist and have valid dimensions
        icon_192 = config.STATIC_DIR / "icons" / "icon-192.png"
        icon_512 = config.STATIC_DIR / "icons" / "icon-512.png"
        self.assertTrue(icon_192.exists())
        self.assertTrue(icon_512.exists())
        self.assertGreater(icon_192.stat().st_size, 500)
        self.assertGreater(icon_512.stat().st_size, 500)


if __name__ == "__main__":
    unittest.main()
