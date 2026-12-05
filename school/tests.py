from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from students.models import Student
from teacher.models import Teacher

from .models import (
    AcademicYear,
    Assessment,
    Classroom,
    Course,
    Enrollment,
    Grade,
    GradeAudit,
    GradeSheet,
    ResultPublication,
    SchoolSettings,
    Subject,
    TeacherAssignment,
)
from .services import (
    annual_result,
    legacy_annual_result,
    promote_students,
    publish_class,
    reopen_sheet,
    save_grades,
)


class GradeSecurityTests(TestCase):
    def test_teacher_grade_selector_redirects_only_to_assigned_subject_class_roster(
        self,
    ):
        self.client.force_login(self.teacher_user)
        url = reverse("school:grade_courses")
        response = self.client.get(
            url,
            {
                "subject": self.subject.pk,
                "classroom": self.classroom.pk,
                "assessment": self.assessment.pk,
            },
        )
        self.assertRedirects(
            response,
            reverse("school:grade_entry", args=[self.course.pk, self.assessment.pk]),
        )
        denied = self.client.get(
            url,
            {
                "subject": self.other_subject.pk,
                "classroom": self.other_classroom.pk,
                "assessment": self.assessment.pk,
            },
        )
        self.assertEqual(denied.status_code, 200)
        self.assertEqual(denied.context["courses"], [])

    @override_settings(DEBUG=False)
    def test_unknown_url_renders_real_404_response(self):
        response = self.client.get("/this-route-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "404", status_code=404)

    def test_unknown_url_in_debug_mode_does_not_show_django_technical_404(self):
        response = self.client.get("/teacher_salary_list/not-a-real-route/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "صفحه پیدا نشد", status_code=404)
        self.assertNotContains(response, "Using the URLconf defined", status_code=404)

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.teacher_user = User.objects.create_user(
            "teacher-one", password="Safe-test-password-1!"
        )
        cls.other_user = User.objects.create_user(
            "teacher-two", password="Safe-test-password-2!"
        )
        cls.manager = User.objects.create_user(
            "manager", password="Safe-test-password-3!"
        )
        enter = Permission.objects.get(
            content_type__app_label="school", codename="enter_grades"
        )
        publish = Permission.objects.get(
            content_type__app_label="school", codename="publish_results"
        )
        cls.teacher_user.user_permissions.add(enter)
        cls.other_user.user_permissions.add(enter)
        cls.manager.user_permissions.add(enter, publish)
        cls.teacher = Teacher.objects.create(
            name="استاد",
            last_name="اول",
            subject="ریاضی",
            address="کابل",
            current_address="کابل",
            email="teacher1@example.test",
            phone="0700000011",
            salary=10000,
            user=cls.teacher_user,
        )
        cls.other_teacher = Teacher.objects.create(
            name="استاد",
            last_name="دوم",
            subject="ساینس",
            address="کابل",
            current_address="کابل",
            email="teacher2@example.test",
            phone="0700000022",
            salary=10000,
            user=cls.other_user,
        )
        cls.year = AcademicYear.objects.create(
            name="۱۴۰۵",
            start_date=date(2026, 3, 21),
            end_date=date(2027, 3, 20),
            is_active=True,
        )
        cls.classroom = Classroom.objects.create(grade=7, section="الف")
        cls.other_classroom = Classroom.objects.create(grade=8, section="الف")
        cls.subject = Subject.objects.create(name="ریاضی", code="MATH-7")
        cls.other_subject = Subject.objects.create(name="ساینس", code="SCI-8")
        cls.course = Course.objects.create(
            year=cls.year, classroom=cls.classroom, subject=cls.subject
        )
        cls.other_course = Course.objects.create(
            year=cls.year, classroom=cls.other_classroom, subject=cls.other_subject
        )
        TeacherAssignment.objects.create(teacher=cls.teacher, course=cls.course)
        TeacherAssignment.objects.create(
            teacher=cls.other_teacher, course=cls.other_course
        )
        cls.assessment = Assessment.objects.create(
            year=cls.year,
            name="امتحان نهایی",
            max_marks=100,
            passing_marks=40,
        )
        cls.student = Student.objects.create(
            name="احمد", father_name="کریم", last_name="احمدی", fees=0
        )
        cls.other_student = Student.objects.create(
            name="زهرا", father_name="علی", last_name="محمدی", fees=0
        )
        cls.enrollment = Enrollment.objects.create(
            student=cls.student, year=cls.year, classroom=cls.classroom
        )
        cls.outside_enrollment = Enrollment.objects.create(
            student=cls.other_student, year=cls.year, classroom=cls.other_classroom
        )
        SchoolSettings.objects.create(
            name="مکتب آزمایشی", overall_pass_percentage=50, require_all_subjects=True
        )

    def test_assigned_teacher_can_save_zero_and_submit_own_roster(self):
        sheet = save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "0"},
            revision=0,
            submit=True,
        )
        grade = Grade.objects.get()
        self.assertEqual(grade.marks, Decimal("0"))
        self.assertEqual(grade.updated_by, self.teacher_user)
        self.assertEqual(sheet.state, "review")
        self.assertEqual(GradeAudit.objects.filter(action="grade").count(), 1)

    def test_other_teacher_and_manager_cannot_change_grade_by_direct_request(self):
        url = reverse("school:grade_entry", args=[self.course.pk, self.assessment.pk])
        payload = {f"mark_{self.enrollment.pk}": "80", "revision": 0, "action": "save"}
        for user in (self.other_user, self.manager):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.post(url, payload).status_code, 403)
        self.assertFalse(Grade.objects.exists())

    def test_teacher_cannot_submit_student_outside_assigned_class(self):
        self.client.force_login(self.teacher_user)
        response = self.client.post(
            reverse("school:grade_entry", args=[self.course.pk, self.assessment.pk]),
            {
                f"mark_{self.outside_enrollment.pk}": "70",
                "revision": 0,
                "action": "save",
            },
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Grade.objects.exists())

    def test_invalid_or_missing_marks_block_review_and_publication(self):
        url = reverse("school:grade_entry", args=[self.course.pk, self.assessment.pk])
        self.client.force_login(self.teacher_user)
        response = self.client.post(
            url,
            {f"mark_{self.enrollment.pk}": "101", "revision": 0, "action": "submit"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "نمره باید بین صفر")
        self.assertFalse(Grade.objects.exists())
        second = Student.objects.create(
            name="مریم", father_name="محمد", last_name="اکبری", fees=0
        )
        Enrollment.objects.create(
            student=second, year=self.year, classroom=self.classroom
        )
        response = self.client.post(
            url, {f"mark_{self.enrollment.pk}": "75", "revision": 0, "action": "submit"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تمام شاگردان")
        with self.assertRaises(ValidationError):
            publish_class(
                self.manager, self.year.pk, self.classroom.pk, self.assessment.pk
            )

    def test_published_grade_is_locked_in_view_model_and_admin(self):
        save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "75"},
            0,
            True,
        )
        publish_class(self.manager, self.year.pk, self.classroom.pk, self.assessment.pk)
        sheet = GradeSheet.objects.get()
        self.client.force_login(self.teacher_user)
        response = self.client.post(
            reverse("school:grade_entry", args=[self.course.pk, self.assessment.pk]),
            {
                f"mark_{self.enrollment.pk}": "90",
                "revision": sheet.revision,
                "action": "save",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "قفل")
        grade = Grade.objects.get()
        grade.marks = 90
        with self.assertRaises(ValidationError):
            grade.save()
        self.assertEqual(grade.__class__.objects.get().marks, Decimal("75"))
        admin = get_user_model().objects.create_superuser(
            "grade-admin", "grade-admin@example.test", "Safe-admin-password-4!"
        )
        self.client.force_login(admin)
        admin_url = reverse("admin:school_grade_change", args=[grade.pk])
        self.assertEqual(
            self.client.post(admin_url, {"marks": "90", "_save": "Save"}).status_code,
            403,
        )
        self.assertEqual(Grade.objects.get().marks, Decimal("75"))

    def test_correction_requires_reopen_reason_and_creates_new_version(self):
        save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "75"},
            0,
            True,
        )
        publish_class(self.manager, self.year.pk, self.classroom.pk, self.assessment.pk)
        sheet = GradeSheet.objects.get()
        with self.assertRaises(ValidationError):
            reopen_sheet(self.manager, sheet.pk, "")
        reopened = reopen_sheet(self.manager, sheet.pk, "تصحیح جمع نمره")
        self.assertEqual(ResultPublication.objects.get().current, True)
        save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "85"},
            reopened.revision,
            True,
        )
        publish_class(self.manager, self.year.pk, self.classroom.pk, self.assessment.pk)
        publications = ResultPublication.objects.order_by("version")
        self.assertEqual(
            list(publications.values_list("version", "current")),
            [(1, False), (2, True)],
        )
        self.assertEqual(publications.last().payload["percentage"], "85.00")
        audit = GradeAudit.objects.get(action="reopen", reason="تصحیح جمع نمره")
        with self.assertRaises(ValidationError):
            audit.delete()
        with self.assertRaises(ValidationError):
            publications.last().delete()

    def test_result_calculation_and_annual_result_use_configured_policy(self):
        save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "49"},
            0,
            True,
        )
        publish_class(self.manager, self.year.pk, self.classroom.pk, self.assessment.pk)
        publication = ResultPublication.objects.get()
        self.assertEqual(publication.payload["percentage"], "49.00")
        self.assertFalse(publication.payload["passed"])
        self.assertFalse(annual_result(self.enrollment)['complete'])
        result = legacy_annual_result(self.enrollment)
        self.assertTrue(result["complete"])
        self.assertEqual(result["percentage"], Decimal("49.00"))
        self.assertFalse(result["passed"])

    def test_publication_never_promotes_students_automatically(self):
        target_year = AcademicYear.objects.create(
            name="۱۴۰۶",
            start_date=date(2027, 3, 21),
            end_date=date(2028, 3, 19),
        )
        Classroom.objects.create(grade=8, section="ب")
        save_grades(
            self.teacher_user,
            self.course.pk,
            self.assessment.pk,
            {self.enrollment.pk: "75"},
            0,
            True,
        )
        publish_class(self.manager, self.year.pk, self.classroom.pk, self.assessment.pk)

        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.status, "active")
        self.assertFalse(
            Enrollment.objects.filter(student=self.student, year=target_year).exists()
        )

    def test_management_can_promote_a_selected_student(self):
        target_year = AcademicYear.objects.create(
            name="۱۴۰۶",
            start_date=date(2027, 3, 21),
            end_date=date(2028, 3, 19),
        )
        target_class = Classroom.objects.create(grade=8, section="ب")
        manage_school = Permission.objects.get(
            content_type__app_label="school", codename="manage_school"
        )
        self.manager.user_permissions.add(manage_school)

        count = promote_students(
            self.manager,
            self.year,
            self.classroom,
            target_year,
            target_class,
            [self.enrollment.pk],
        )

        self.assertEqual(count, 1)
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.status, "promoted")
        promoted = Enrollment.objects.get(student=self.student, year=target_year)
        self.assertEqual(promoted.classroom, target_class)

    def test_assignment_identity_is_historical_and_only_one_active_exists(self):
        assignment = TeacherAssignment.objects.get(course=self.course)
        assignment.teacher = self.other_teacher
        with self.assertRaises(ValidationError):
            assignment.save()
        assignment.refresh_from_db()
        assignment.is_active = False
        assignment.save()
        replacement = TeacherAssignment.objects.create(
            teacher=self.other_teacher, course=self.course
        )
        self.assertTrue(replacement.is_active)
        self.assertEqual(
            TeacherAssignment.objects.filter(course=self.course).count(), 2
        )
        self.course.subject = self.other_subject
        with self.assertRaises(ValidationError):
            self.course.save()


class SchoolRoleTests(TestCase):
    def test_roles_authorize_audited_corrections_only_for_management(self):
        from django.contrib.auth.models import Group

        call_command("setup_school_roles", verbosity=0)
        management = Group.objects.get(name="School Management")
        finance = Group.objects.get(name="Finance Staff")
        self.assertTrue(
            management.permissions.filter(
                content_type__app_label="school", codename="publish_results"
            ).exists()
        )
        self.assertTrue(
            finance.permissions.filter(
                content_type__app_label="Finance", codename="add_paingfee"
            ).exists()
        )
        self.assertTrue(
            management.permissions.filter(
                content_type__app_label="Finance", codename="change_paingfee"
            ).exists()
        )
        self.assertFalse(
            finance.permissions.filter(
                content_type__app_label="Finance",
                codename__in=[
                    "change_fee",
                    "change_paingfee",
                    "change_teachersalaries",
                ],
            ).exists()
        )
        for group in (management, finance):
            self.assertFalse(
                group.permissions.filter(
                    content_type__app_label="Finance",
                    codename__in=[
                        "delete_paingfee",
                        "delete_fee",
                        "delete_teachersalaries",
                    ],
                ).exists()
            )
