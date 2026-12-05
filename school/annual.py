"""Annual grading built on assigned course sheets, with immutable publications."""
import base64
import uuid
import mimetypes
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Max

from .models import (ANNUAL_COMPONENTS, AcademicYear, AnnualComponent, AnnualPolicy,
                     AnnualPublication, AnnualSubjectRule, Assessment, Attendance,
                     Course, Enrollment, Grade, GradeAudit, GradeSheet, ResultPublication,
                     SchoolSettings)


def _manager(user):
    if not user.is_active or not user.has_perm('school.manage_school'):
        raise PermissionDenied


def _limits(policy, subject_id):
    return AnnualSubjectRule.objects.filter(policy=policy, subject_id=subject_id).first() or policy


def _sync_components(policy):
    for item in AnnualComponent.objects.filter(policy=policy).select_related('assessment'):
        limits = _limits(policy, item.subject_id)
        field = dict((key, name) for key, _, name in ANNUAL_COMPONENTS)[item.key]
        assessment = item.assessment
        assessment.max_marks = getattr(limits, field)
        assessment._annual_policy_sync = True
        assessment.save()


@transaction.atomic
def save_policy(user, form):
    _manager(user)
    policy = form.save(commit=False)
    AcademicYear.objects.select_for_update().get(pk=policy.year_id)
    if policy.pk:
        old = AnnualPolicy.objects.select_for_update().get(pk=policy.pk)
        fields = ('year_id', 'midyear_max', 'annual_max', 'activity_max', 'homework_max', 'subject_pass', 'overall_pass', 'require_all_subjects')
        policy.version = old.version + (1 if any(getattr(old, field) != getattr(policy, field) for field in fields) else 0)
    policy._authorized_policy = True
    policy.save()
    _sync_components(policy)
    return policy


@transaction.atomic
def save_subject_rule(user, policy_id, form):
    _manager(user)
    policy = AnnualPolicy.objects.select_for_update().get(pk=policy_id)
    if Grade.objects.filter(assessment__annual_component__policy=policy).exists():
        raise ValidationError('پس از ثبت نمره، قواعد این سال قفل است.')
    rule = form.save(commit=False)
    rule.policy = policy
    if not Course.objects.filter(year=policy.year, subject=rule.subject).exists():
        raise ValidationError('مضمون باید در همین سال در یک صنف تعریف شده باشد.')
    rule._authorized_policy = True
    rule.save()
    policy.version += 1
    policy._authorized_policy = True
    policy.save()
    _sync_components(policy)
    return rule


def _ensure_components(policy, subject):
    limits = _limits(policy, subject.pk)
    result = {}
    for key, label, field in ANNUAL_COMPONENTS:
        item = AnnualComponent.objects.filter(policy=policy, subject=subject, key=key).select_related('assessment').first()
        if not item:
            # Internal names are identifiers only; existing assessments are never matched by label.
            assessment = Assessment.objects.create(year=policy.year, name=f'ANNUAL-{uuid.uuid4().hex}',
                max_marks=getattr(limits, field), passing_marks=0, weight=1, required=False)
            item = AnnualComponent.objects.create(policy=policy, subject=subject, key=key, assessment=assessment)
        result[key] = item
    return result


@transaction.atomic
def save_annual_grades(user, course_id, values, revisions, submit=False):
    from .services import _assigned, save_grades
    course = Course.objects.select_related('year', 'subject').get(pk=course_id)
    _assigned(user, course)
    policy = AnnualPolicy.objects.select_for_update().get(year=course.year)
    components = _ensure_components(policy, course.subject)
    if set(values) != {key for key, _, _ in ANNUAL_COMPONENTS} or set(revisions) != set(values):
        raise ValidationError('چهار بخش و نسخهٔ جدول‌ها الزامی است.')
    for key, _, _ in ANNUAL_COMPONENTS:
        sheet = GradeSheet.objects.select_for_update().filter(course=course, assessment=components[key].assessment).first()
        if sheet and sheet.state != 'draft':
            if revisions[key] != sheet.revision or values[key]:
                raise ValidationError('بخش قفل‌شده تغییر کرده است؛ صفحه را تازه کنید.')
            continue
        save_grades(user, course.pk, components[key].assessment_id, values[key], revisions[key], submit=submit)


def calculate_annual(courses, grades, policy, limits_by_subject=None):
    rows, total, maximum, weighted, weights = [], Decimal(0), Decimal(0), Decimal(0), Decimal(0)
    if limits_by_subject is None:
        limits_by_subject = {rule.subject_id: rule for rule in AnnualSubjectRule.objects.filter(policy=policy)}
    for course in courses:
        limits = limits_by_subject.get(course.subject_id, policy)
        parts = []
        score = Decimal(0)
        for key, label, field in ANNUAL_COMPONENTS:
            value = grades.get((course.pk, key))
            cap = getattr(limits, field)
            if value is None:
                raise ValidationError(f'نمرهٔ {course.subject.name} / {label} تکمیل نیست.')
            if not Decimal(0) <= value <= cap:
                raise ValidationError('نمره خارج از حد تعیین‌شده است.')
            score += value
            parts.append({'key': key, 'label': label, 'mark': str(value), 'maximum': str(cap)})
        rows.append({'course_id': course.pk, 'subject_id': course.subject_id, 'subject': course.subject.name,
                     'components': parts, 'total': str(score), 'maximum': '100',
                     'passed': score >= limits.subject_pass, 'subject_pass': str(limits.subject_pass), 'weight': str(course.weight)})
        total += score
        maximum += Decimal(100)
        weighted += score * course.weight
        weights += course.weight
    if not rows or not weights:
        raise ValidationError('برای این صنف مضمون تعریف نشده است.')
    exact_percentage = weighted / weights
    percentage = exact_percentage.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return {'rows': rows, 'total': str(total), 'maximum': str(maximum), 'percentage': str(percentage), 'percentage_exact': str(exact_percentage),
            'passed': exact_percentage >= policy.overall_pass and (not policy.require_all_subjects or all(row['passed'] for row in rows))}


def _school_snapshot():
    school = SchoolSettings.objects.first() or SchoolSettings()
    logo_data = ''
    if school.logo:
        try:
            school.logo.open('rb')
            logo = school.logo.read(2 * 1024 * 1024 + 1)
            school.logo.close()
        except OSError as exc:
            raise ValidationError('نشان مکتب برای ثبت نسخه در دسترس نیست.') from exc
        if len(logo) > 2 * 1024 * 1024:
            raise ValidationError('نشان مکتب برای اطلاع‌نامه از ۲ مگابایت بزرگ‌تر است.')
        logo_data = base64.b64encode(logo).decode('ascii')
    logo_mime = mimetypes.guess_type(school.logo.name)[0] if school.logo else None
    return {'name': school.name, 'address': school.address, 'phone': school.phone,
            'email': school.email, 'print_details': school.print_details, 'logo_data': logo_data,
            'logo_mime': logo_mime if logo_mime in ('image/png', 'image/jpeg', 'image/gif', 'image/webp') else 'image/png'}


@transaction.atomic
def publish_annual_class(user, year_id, classroom_id, reason=''):
    if not user.is_active or not user.has_perm('school.publish_results'):
        raise PermissionDenied
    policy = AnnualPolicy.objects.select_for_update().get(year_id=year_id)
    courses = list(Course.objects.select_for_update().filter(year_id=year_id, classroom_id=classroom_id).select_related('subject').order_by('pk'))
    enrollments = list(Enrollment.objects.select_for_update().filter(year_id=year_id, classroom_id=classroom_id).select_related('student', 'classroom', 'year').order_by('pk'))
    if not courses or not enrollments:
        raise ValidationError('صنف باید مضمون و شاگرد داشته باشد.')
    components = {(c.subject_id, c.key): c for c in AnnualComponent.objects.filter(policy=policy, subject_id__in=[c.subject_id for c in courses])}
    sheets = {(s.course_id, s.assessment_id): s for s in GradeSheet.objects.select_for_update().filter(course__in=courses, assessment__annual_component__policy=policy)}
    sources = {}
    for course in courses:
        sources[str(course.pk)] = {}
        for key, _, _ in ANNUAL_COMPONENTS:
            component = components.get((course.subject_id, key))
            sheet = sheets.get((course.pk, component.assessment_id)) if component else None
            if not sheet or sheet.state not in ('review', 'published'):
                raise ValidationError('تمام چهار بخش همهٔ مضامین باید تکمیل و برای بررسی ارسال شوند.')
            sources[str(course.pk)][key] = {'sheet_id': sheet.pk, 'revision': sheet.revision, 'assessment_id': component.assessment_id}
    previous = {p.enrollment_id: p for p in AnnualPublication.objects.filter(enrollment__in=enrollments, current=True)}
    reason = (reason or '').strip()
    if previous and not reason:
        raise ValidationError('برای نشر نسخهٔ اصلاح‌شده دلیل الزامی است.')
    grade_map = {}
    for grade in Grade.objects.filter(enrollment__in=enrollments, course__in=courses, assessment__annual_component__policy=policy).select_related('assessment__annual_component'):
        grade_map.setdefault(grade.enrollment_id, {})[(grade.course_id, grade.assessment.annual_component.key)] = grade.marks
    school = _school_snapshot()
    limits_by_subject = {rule.subject_id: rule for rule in AnnualSubjectRule.objects.filter(policy=policy)}
    legacy_versions = {(p.enrollment_id, p.assessment_id): p.version for p in ResultPublication.objects.filter(enrollment__in=enrollments, current=True)}
    attendance_by_enrollment = {}
    attendance = Attendance.objects.filter(enrollment__in=enrollments, date__gte=policy.year.start_date, date__lte=policy.year.end_date)
    for record in attendance.values('enrollment_id', 'status').annotate(count=Count('pk')):
        attendance_by_enrollment.setdefault(record['enrollment_id'], {})[record['status']] = record['count']
    prepared = []
    for enrollment in enrollments:
        result = calculate_annual(courses, grade_map.get(enrollment.pk, {}), policy, limits_by_subject)
        counts = {status: 0 for status, _ in Attendance.STATUS}
        for status, count in attendance_by_enrollment.get(enrollment.pk, {}).items():
            if status in counts:
                counts[status] = count
        result.update({'report_type': 'annual', 'school': school, 'student': {'name': enrollment.student.name, 'last_name': enrollment.student.last_name,
            'father_name': enrollment.student.father_name, 'admission_number': enrollment.student.admission_number},
            'classroom': str(enrollment.classroom), 'year': enrollment.year.name, 'assessment': 'نتیجهٔ سالانه',
            'attendance': counts, 'policy': {'id': policy.pk, 'version': policy.version, 'overall_pass': str(policy.overall_pass), 'require_all_subjects': policy.require_all_subjects},
            'source_versions': {course_id: {key: {**source, 'assessment_publication_version': legacy_versions.get((enrollment.pk, source['assessment_id']))}
                                            for key, source in values.items()} for course_id, values in sources.items()}})
        prepared.append((enrollment, result))
    versions = dict(AnnualPublication.objects.filter(enrollment__in=enrollments).values('enrollment_id').annotate(v=Max('version')).values_list('enrollment_id', 'v'))
    AnnualPublication.objects.filter(enrollment__in=enrollments, current=True)._supersede()
    for enrollment, payload in prepared:
        item = AnnualPublication(enrollment=enrollment, version=versions.get(enrollment.pk, 0) + 1, payload=payload, published_by=user, correction_reason=reason)
        item._authorized_publish = True
        item.save()
    for sheet in sheets.values():
        if sheet.state != 'published':
            sheet.state = 'published'
            sheet.revision += 1
            sheet.save()
            GradeAudit.objects.create(sheet=sheet, actor=user, action='publish')
    return len(prepared)
