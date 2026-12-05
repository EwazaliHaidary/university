from copy import deepcopy
from datetime import date
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.core.files.base import ContentFile
from django.urls import reverse
from pypdf import PdfReader

from students.models import Student
from teacher.models import Teacher
from .annual import calculate_annual, publish_annual_class, save_annual_grades, save_policy, save_subject_rule
from .forms import AnnualPolicyForm, AnnualSubjectRuleForm
from .models import (ANNUAL_COMPONENTS, AcademicYear, AnnualComponent, AnnualPolicy, AnnualPublication,
                     Assessment, Attendance, Classroom, Course, Enrollment, Grade, GradeSheet,
                     SchoolSettings, Subject, TeacherAssignment)
from .services import annual_result, reopen_sheet


class AnnualGradingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.manager = users.objects.create_user('annual-manager', is_staff=True, is_superuser=True)
        cls.teacher_user = users.objects.create_user('annual-teacher')
        cls.teacher_user.user_permissions.add(Permission.objects.get(content_type__app_label='school', codename='enter_grades'))
        cls.other = users.objects.create_user('annual-outsider')
        cls.other.user_permissions.add(Permission.objects.get(content_type__app_label='school', codename='enter_grades'))
        cls.year = AcademicYear.objects.create(name='آزمایشی ۱۴۰۵', start_date=date(2026, 3, 21), end_date=date(2027, 3, 20))
        cls.classroom = Classroom.objects.create(grade=7, section='A')
        cls.subject = Subject.objects.create(name='ریاضی', code='MATH-ANNUAL')
        cls.course = Course.objects.create(year=cls.year, classroom=cls.classroom, subject=cls.subject)
        teacher = Teacher.objects.create(name='استاد', last_name='آزمایشی', subject='ریاضی', address='کابل', current_address='کابل', email='annual@example.test', phone='0700000061', salary=1000, user=cls.teacher_user)
        TeacherAssignment.objects.create(teacher=teacher, course=cls.course)
        student = Student.objects.create(name='شاگرد', father_name='پدر', last_name='آزمایشی', fees=1000)
        cls.enrollment = Enrollment.objects.create(student=student, year=cls.year, classroom=cls.classroom)
        cls.policy = AnnualPolicy(year=cls.year)
        cls.policy._authorized_policy = True
        cls.policy.save()

    def values(self, mid='16', annual='48', activity='8', homework='9'):
        return {key: {self.enrollment.pk: value} for key, value in zip(('midyear', 'annual', 'activity', 'homework'), (mid, annual, activity, homework))}

    def revisions(self):
        components = AnnualComponent.objects.filter(policy=self.policy, subject=self.subject)
        sheets = {s.assessment_id: s for s in GradeSheet.objects.filter(course=self.course)}
        items = {c.key: sheets.get(c.assessment_id) for c in components}
        return {key: items[key].revision if items.get(key) else 0 for key, _, _ in ANNUAL_COMPONENTS}

    def submit(self, values=None):
        save_annual_grades(self.teacher_user, self.course.pk, values or self.values(), self.revisions(), submit=True)

    def test_policy_validation_lock_and_no_legacy_mapping(self):
        legacy = Assessment.objects.create(year=self.year, name='امتحان وسط سال', max_marks=20, passing_marks=10)
        values = {'year': self.year.pk, 'midyear_max': 20, 'annual_max': 60, 'activity_max': 10, 'homework_max': 9, 'subject_pass': 40, 'overall_pass': 40, 'require_all_subjects': 'on'}
        form = AnnualPolicyForm(values, instance=self.policy)
        self.assertFalse(form.is_valid())
        for field, bad in (('homework_max', -1), ('subject_pass', 101), ('overall_pass', 101)):
            invalid = AnnualPolicyForm({**values, 'homework_max': 10, field: bad}, instance=self.policy)
            self.assertFalse(invalid.is_valid())
        save_annual_grades(self.teacher_user, self.course.pk, self.values(), self.revisions())
        self.assertFalse(AnnualComponent.objects.filter(assessment=legacy).exists())
        self.policy.refresh_from_db()
        self.policy.subject_pass = 50
        self.policy._authorized_policy = True
        with self.assertRaises(ValidationError):
            self.policy.save()

    def test_policy_setup_requires_manager_and_saves_year_configuration(self):
        year = AcademicYear.objects.create(name='آزمایشی ۱۴۰۶', start_date=date(2027, 3, 21), end_date=date(2028, 3, 19))
        data = {'year': year.pk, 'midyear_max': 20, 'annual_max': 60, 'activity_max': 10, 'homework_max': 10, 'subject_pass': 40, 'overall_pass': 45, 'require_all_subjects': 'on'}
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('school:annual_policy'), data).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(reverse('school:annual_policy'), data).status_code, 302)
        self.assertEqual(AnnualPolicy.objects.get(year=year).overall_pass, Decimal('45'))

    def test_override_and_weighted_annual_calculation(self):
        rule_form = AnnualSubjectRuleForm({'subject': self.subject.pk, 'midyear_max': 25, 'annual_max': 55, 'activity_max': 10, 'homework_max': 10, 'subject_pass': 81})
        rule_form.instance.policy = self.policy
        self.assertTrue(rule_form.is_valid(), rule_form.errors)
        save_subject_rule(self.manager, self.policy.pk, rule_form)
        self.policy.refresh_from_db()
        result = calculate_annual([self.course], {(self.course.pk, 'midyear'): Decimal(16), (self.course.pk, 'annual'): Decimal(48), (self.course.pk, 'activity'): Decimal(8), (self.course.pk, 'homework'): Decimal(9)}, self.policy)
        self.assertEqual(result['total'], '81')
        self.assertEqual(result['maximum'], '100')
        self.assertEqual(result['percentage'], '81.00')
        self.assertTrue(result['passed'])
        self.assertEqual(result['rows'][0]['components'][0]['maximum'], '25.00')

    def test_draft_zero_blank_caps_and_permission(self):
        with self.assertRaises(PermissionDenied):
            save_annual_grades(self.other, self.course.pk, self.values(), self.revisions())
        with self.assertRaises(ValidationError):
            save_annual_grades(self.teacher_user, self.course.pk, self.values(mid='-1'), self.revisions())
        with self.assertRaises(ValidationError):
            save_annual_grades(self.teacher_user, self.course.pk, self.values(annual='61'), self.revisions())
        save_annual_grades(self.teacher_user, self.course.pk, self.values(mid='0', homework=''), self.revisions())
        self.assertTrue(Grade.objects.filter(enrollment=self.enrollment, assessment__annual_component__key='midyear', marks=0).exists())
        self.assertFalse(Grade.objects.filter(enrollment=self.enrollment, assessment__annual_component__key='homework').exists())
        with self.assertRaises(ValidationError):
            save_annual_grades(self.teacher_user, self.course.pk, self.values(mid='0', homework=''), self.revisions(), submit=True)
        self.assertEqual(self.client.force_login(self.other), None)
        self.assertEqual(self.client.get(reverse('school:annual_grade_entry', args=[self.course.pk])).status_code, 403)

    def test_policy_remains_locked_after_recorded_marks_are_cleared(self):
        save_annual_grades(self.teacher_user, self.course.pk, self.values(mid='16', annual='', activity='', homework=''), self.revisions())
        save_annual_grades(self.teacher_user, self.course.pk, self.values(mid='', annual='', activity='', homework=''), self.revisions())
        self.assertFalse(Grade.objects.filter(assessment__annual_component__policy=self.policy, marks__isnull=False).exists())
        self.policy.refresh_from_db()
        self.policy.overall_pass = 50
        self.policy._authorized_policy = True
        with self.assertRaises(ValidationError):
            self.policy.save()

    def test_exact_caps_and_threshold(self):
        self.submit(self.values(mid='20', annual='60', activity='10', homework='10'))
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        payload = AnnualPublication.objects.get(enrollment=self.enrollment).payload
        self.assertEqual(Decimal(payload['total']), Decimal('100'))
        self.assertTrue(payload['passed'])
        self.assertEqual(annual_result(self.enrollment)['percentage'], payload['percentage'])

    def test_weighted_percentage_and_pass_boundaries(self):
        other_subject = Subject.objects.create(name='دری', code='DARI-ANNUAL')
        other_course = Course.objects.create(year=self.year, classroom=self.classroom, subject=other_subject, weight=3)
        grades = {(self.course.pk, key): Decimal(value) for key, value in (('midyear', '16'), ('annual', '48'), ('activity', '8'), ('homework', '9'))}
        grades.update({(other_course.pk, key): Decimal(value) for key, value in (('midyear', '10'), ('annual', '30'), ('activity', '5'), ('homework', '5'))})
        result = calculate_annual([self.course, other_course], grades, self.policy)
        self.assertEqual((result['total'], result['maximum'], result['percentage']), ('131', '200', '57.75'))
        other_course.weight = Decimal(1)
        self.assertEqual(calculate_annual([self.course, other_course], grades, self.policy)['percentage'], '65.50')
        boundary = {(self.course.pk, key): Decimal(value) for key, value in (('midyear', '10'), ('annual', '20'), ('activity', '5'), ('homework', '5'))}
        self.assertTrue(calculate_annual([self.course], boundary, self.policy)['passed'])
        boundary[(self.course.pk, 'homework')] = Decimal('4.99')
        self.assertFalse(calculate_annual([self.course], boundary, self.policy)['passed'])
        grades.update({(self.course.pk, key): Decimal(value) for key, value in (('midyear', '10'), ('annual', '19'), ('activity', '5'), ('homework', '5'))})
        self.assertFalse(calculate_annual([self.course, other_course], grades, self.policy)['passed'])
        self.policy.require_all_subjects = False
        self.assertTrue(calculate_annual([self.course, other_course], grades, self.policy)['passed'])
        self.course.weight = Decimal(3)
        grades.update({(self.course.pk, key): Decimal(value) for key, value in (('midyear', '10'), ('annual', '20'), ('activity', '5'), ('homework', '5'))})
        grades.update({(other_course.pk, key): Decimal(value) for key, value in (('midyear', '10'), ('annual', '20'), ('activity', '5'), ('homework', '4.99'))})
        rounded = calculate_annual([self.course, other_course], grades, self.policy)
        self.assertEqual(rounded['percentage'], '40.00')
        self.assertFalse(rounded['passed'])

    def test_teacher_entry_and_manager_review_views(self):
        self.client.force_login(self.teacher_user)
        url = reverse('school:annual_grade_entry', args=[self.course.pk])
        page = self.client.get(url)
        self.assertContains(page, f'mark_{self.enrollment.pk}_midyear')
        values = {'revision_midyear': 0, 'revision_annual': 0, 'revision_activity': 0, 'revision_homework': 0, 'action': 'submit'}
        for key, marks in self.values().items():
            values[f'mark_{self.enrollment.pk}_{key}'] = marks[self.enrollment.pk]
        self.assertEqual(self.client.post(url, values).status_code, 302)
        self.client.force_login(self.manager)
        review = self.client.get(reverse('school:annual_review'), {'year': self.year.pk, 'classroom': self.classroom.pk})
        self.assertContains(review, '16.00')
        self.assertContains(review, '48.00')
        response = self.client.post(reverse('school:annual_review'), {'year': self.year.pk, 'classroom': self.classroom.pk, 'action': 'publish'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AnnualPublication.objects.filter(enrollment=self.enrollment).exists())

    def test_missing_or_unreviewed_cannot_publish(self):
        save_annual_grades(self.teacher_user, self.course.pk, self.values(), self.revisions())
        with self.assertRaises(ValidationError):
            publish_annual_class(self.manager, self.year.pk, self.classroom.pk)

    def test_attendance_includes_both_year_boundaries_only(self):
        self.submit()
        for day in (self.year.start_date, self.year.end_date):
            Attendance.objects.create(enrollment=self.enrollment, date=day, status='present', recorded_by=self.manager)
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        attendance = AnnualPublication.objects.get(enrollment=self.enrollment).payload['attendance']
        self.assertEqual(attendance, {'present': 2, 'absent': 0, 'late': 0, 'excused': 0})

    def test_attendance_snapshot_and_correction_preserve_history(self):
        self.submit()
        for day, status in ((date(2026, 4, 1), 'present'), (date(2026, 4, 2), 'absent'), (date(2026, 4, 3), 'late'), (date(2026, 4, 4), 'excused')):
            Attendance.objects.create(enrollment=self.enrollment, date=day, status=status, recorded_by=self.manager)
        Attendance.objects.bulk_create([Attendance(enrollment=self.enrollment, date=date(2027, 4, 1), status='absent', recorded_by=self.manager)])
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        old = AnnualPublication.objects.get(enrollment=self.enrollment)
        original = deepcopy(old.payload)
        self.assertEqual(original['attendance'], {'present': 1, 'absent': 1, 'late': 1, 'excused': 1})
        self.assertEqual(Decimal(original['total']), Decimal(81))
        self.assertTrue(original['source_versions'][str(self.course.pk)]['midyear']['revision'])
        Attendance.objects.create(enrollment=self.enrollment, date=date(2026, 4, 5), status='present', recorded_by=self.manager)
        with self.assertRaises(ValidationError):
            publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk, reason='اصلاح حاضری')
        old.refresh_from_db()
        self.assertFalse(old.current)
        self.assertEqual(old.payload, original)
        current = AnnualPublication.objects.get(enrollment=self.enrollment, current=True)
        self.assertEqual(current.version, 2)
        self.assertEqual(current.payload['attendance']['present'], 2)
        self.assertEqual(current.correction_reason, 'اصلاح حاضری')
        AnnualPolicy.objects.filter(pk=self.policy.pk).update(overall_pass=100)
        old.refresh_from_db()
        self.assertEqual(old.payload, original)
        with self.assertRaises(ValidationError):
            old.payload = {}
            old.save()

    def test_reopen_one_component_then_correct(self):
        self.submit()
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        sheet = GradeSheet.objects.get(course=self.course, assessment__annual_component__key='midyear')
        with self.assertRaises(ValidationError):
            reopen_sheet(self.manager, sheet.pk, '')
        reopen_sheet(self.manager, sheet.pk, 'اصلاح نمره')
        revisions = {f'revision_{key}': value for key, value in self.revisions().items()}
        self.client.force_login(self.teacher_user)
        url = reverse('school:annual_grade_entry', args=[self.course.pk])
        self.assertContains(self.client.get(url), 'قفل')
        response = self.client.post(url, {**revisions, f'mark_{self.enrollment.pk}_midyear': '20', 'action': 'submit'})
        self.assertEqual(response.status_code, 302)
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk, reason='اصلاح نمره')
        self.assertEqual(Decimal(AnnualPublication.objects.get(current=True).payload['total']), Decimal(85))

    def test_single_bulk_pdf_and_class_restrictions(self):
        self.submit()
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        first = AnnualPublication.objects.get(enrollment=self.enrollment)
        other_class = Classroom.objects.create(grade=7, section='B')
        other_student = Student.objects.create(name='دوم', last_name='نمونه', father_name='پدر', fees=1000)
        other_enrollment = Enrollment.objects.create(student=other_student, year=self.year, classroom=other_class)
        payload = deepcopy(first.payload)
        payload['student']['admission_number'] = 'OTHER-CLASS-ONLY'
        item = AnnualPublication(enrollment=other_enrollment, version=1, payload=payload, published_by=self.manager)
        item._authorized_publish = True
        item.save()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('school:annual_report_pdf', args=[first.pk])).status_code, 403)
        self.client.force_login(self.manager)
        html = self.client.get(reverse('school:annual_report_card', args=[first.pk]))
        self.assertContains(html, '81')
        self.assertContains(html, 'حاضر')
        pdf = self.client.get(reverse('school:annual_report_pdf', args=[first.pk]))
        document = PdfReader(BytesIO(b''.join(pdf.streaming_content)))
        pdf.close()
        self.assertAlmostEqual(float(document.pages[0].mediabox.width), 595.28, places=1)
        self.assertAlmostEqual(float(document.pages[0].mediabox.height), 841.89, places=1)
        self.assertIn(self.enrollment.student.admission_number, document.pages[0].extract_text())
        for number in ('16/20', '48/60', '8/10', '9/10', '81'):
            self.assertIn(number, document.pages[0].extract_text())
        bulk = self.client.get(reverse('school:annual_bulk_report_pdf'), {'year': self.year.pk, 'classroom': self.classroom.pk})
        text = '\n'.join(page.extract_text() for page in PdfReader(BytesIO(b''.join(bulk.streaming_content))).pages)
        bulk.close()
        self.assertIn(self.enrollment.student.admission_number, text)
        self.assertNotIn('OTHER-CLASS-ONLY', text)

    def test_long_annual_pdfs_start_each_student_on_a_new_page(self):
        from types import SimpleNamespace
        from django.utils import timezone
        from .pdf import build_annual_report_pdf
        self.submit()
        publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
        item = AnnualPublication.objects.get(enrollment=self.enrollment)
        long_payload = deepcopy(item.payload)
        long_payload['rows'] *= 80
        second = deepcopy(item.payload)
        second['student']['admission_number'] = 'LAST-STUDENT-ONLY'
        records = [SimpleNamespace(pk=1, version=1, payload=long_payload, published_at=timezone.now()),
                   SimpleNamespace(pk=2, version=1, payload=second, published_at=timezone.now())]
        with build_annual_report_pdf(records) as stream:
            pages = PdfReader(stream).pages
            self.assertGreater(len(pages), 2)
            self.assertIn('LAST-STUDENT-ONLY', pages[-1].extract_text())
            self.assertNotIn('LAST-STUDENT-ONLY', pages[-2].extract_text())

    def test_published_logo_is_snapshotted_for_future_prints(self):
        from PIL import Image
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            image = BytesIO()
            Image.new('RGB', (12, 12), 'navy').save(image, format='PNG')
            school = SchoolSettings.objects.create(name='مکتب آزمایشی')
            school.logo.save('fictional-logo.png', ContentFile(image.getvalue()))
            self.submit()
            publish_annual_class(self.manager, self.year.pk, self.classroom.pk)
            publication = AnnualPublication.objects.get(enrollment=self.enrollment)
            self.assertTrue(publication.payload['school']['logo_data'])
            school.logo.delete(save=True)
            self.client.force_login(self.manager)
            response = self.client.get(reverse('school:annual_report_pdf', args=[publication.pk]))
            pdf = PdfReader(BytesIO(b''.join(response.streaming_content)))
            response.close()
            self.assertIn('/XObject', pdf.pages[0]['/Resources'])
