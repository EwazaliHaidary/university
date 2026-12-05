from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max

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
    TeacherAssignment,
)


def _assigned(user, course):
    if not user.is_active or not user.has_perm("school.enter_grades"):
        raise PermissionDenied("صلاحیت ورود نمرات ندارید.")
    if not TeacherAssignment.objects.filter(
        course=course, teacher__user=user, teacher__is_active=True, is_active=True
    ).exists():
        raise PermissionDenied("شما استاد موظف این مضمون نیستید.")


def _parse_mark(value, maximum):
    if value is None or str(value).strip() == "":
        return None
    try:
        mark = Decimal(str(value))
        if (
            not mark.is_finite()
            or mark < 0
            or mark > maximum
            or mark.as_tuple().exponent < -2
        ):
            raise ValueError
        return mark
    except (InvalidOperation, ValueError):
        raise ValidationError(
            f"نمره باید بین صفر و {maximum} و حداکثر دو رقم اعشار باشد."
        )


@transaction.atomic
def save_grades(user, course_id, assessment_id, values, revision, submit=False):
    from .models import AnnualComponent, AnnualPolicy
    annual_component = AnnualComponent.objects.filter(assessment_id=assessment_id).select_related('policy').first()
    if annual_component:
        AnnualPolicy.objects.select_for_update().get(pk=annual_component.policy_id)
    course = Course.objects.select_for_update().get(pk=course_id)
    _assigned(user, course)
    if annual_component and (annual_component.subject_id != course.subject_id or annual_component.policy.year_id != course.year_id):
        raise PermissionDenied('این بخش مربوط مضمون موظف نیست.')
    assessment = Assessment.objects.get(pk=assessment_id, year=course.year)
    sheet, _ = GradeSheet.objects.get_or_create(course=course, assessment=assessment)
    sheet = GradeSheet.objects.select_for_update().get(pk=sheet.pk)
    if sheet.state != "draft":
        raise ValidationError(
            "جدول برای بررسی یا نشر قفل است؛ مدیریت باید آن را با دلیل باز کند."
        )
    if revision != sheet.revision:
        raise ValidationError("جدول توسط شخص دیگری تغییر کرده است؛ صفحه را تازه کنید.")
    roster = {
        e.pk: e
        for e in Enrollment.objects.filter(
            year=course.year, classroom=course.classroom
        ).select_related("student")
    }
    parsed = {}
    for enrollment_id, value in values.items():
        if enrollment_id not in roster:
            raise PermissionDenied("شاگرد خارج از صنف یا سال موظف است.")
        try:
            parsed[enrollment_id] = _parse_mark(value, assessment.max_marks)
        except ValidationError as exc:
            raise ValidationError(f"{roster[enrollment_id].student}: {exc.messages[0]}")
    existing = {
        g.enrollment_id: g
        for g in Grade.objects.filter(course=course, assessment=assessment)
    }
    if submit and (
        not roster
        or any(
            parsed.get(pk, existing[pk].marks if pk in existing else None) is None
            for pk in roster
        )
    ):
        raise ValidationError(
            "نمرهٔ تمام شاگردان باید تکمیل شود؛ خانهٔ خالی با صفر فرق دارد."
        )
    for enrollment_id, mark in parsed.items():
        grade = existing.get(enrollment_id)
        old = grade.marks if grade else None
        if grade is None:
            if mark is None:
                continue
            grade = Grade(
                enrollment=roster[enrollment_id], course=course, assessment=assessment
            )
        if grade.pk and old == mark:
            continue
        grade.marks = mark
        grade.updated_by = user
        grade._authorized_write = True
        grade.save()
        GradeAudit.objects.create(
            sheet=sheet,
            enrollment_id=enrollment_id,
            actor=user,
            action="grade",
            old_marks=old,
            new_marks=mark,
        )
    sheet.revision += 1
    if submit:
        sheet.state = "review"
        GradeAudit.objects.create(sheet=sheet, actor=user, action="submit")
    sheet.save()
    return sheet


@transaction.atomic
def reopen_sheet(user, sheet_id, reason):
    if not user.has_perm("school.publish_results"):
        raise PermissionDenied
    reason = reason.strip()
    if not reason:
        raise ValidationError("دلیل بازگشایی الزامی است.")
    sheet = GradeSheet.objects.select_for_update().get(pk=sheet_id)
    if sheet.state == "draft":
        raise ValidationError("این جدول از قبل باز است.")
    GradeAudit.objects.create(sheet=sheet, actor=user, action="reopen", reason=reason)
    sheet.state = "draft"
    sheet.revision += 1
    sheet.save()
    return sheet


def calculate_result(courses, marks, assessment, policy):
    rows, total, maximum, weighted, weights = (
        [],
        Decimal(0),
        Decimal(0),
        Decimal(0),
        Decimal(0),
    )
    for course in courses:
        mark = marks.get(course.pk)
        if mark is None:
            raise ValidationError(f"نمرهٔ {course.subject.name} تکمیل نیست.")
        if not Decimal(0) <= mark <= assessment.max_marks:
            raise ValidationError("نمره خارج از حدود مجاز است.")
        rows.append(
            {
                "course_id": course.pk,
                "subject_id": course.subject_id,
                "subject": course.subject.name,
                "marks": str(mark),
                "maximum": str(assessment.max_marks),
                "passed": mark >= assessment.passing_marks,
                "weight": str(course.weight),
            }
        )
        total += mark
        maximum += assessment.max_marks
        weighted += mark / assessment.max_marks * 100 * course.weight
        weights += course.weight
    if not rows or not weights:
        raise ValidationError("برای این صنف مضمون تعریف نشده است.")
    percentage = (weighted / weights).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    passed = percentage >= policy.overall_pass_percentage and (
        not policy.require_all_subjects or all(row["passed"] for row in rows)
    )
    return {
        "rows": rows,
        "total": str(total),
        "maximum": str(maximum),
        "percentage": str(percentage),
        "passed": passed,
        "policy": {
            "overall_pass_percentage": str(policy.overall_pass_percentage),
            "require_all_subjects": policy.require_all_subjects,
            "subject_passing_marks": str(assessment.passing_marks),
        },
    }


@transaction.atomic
def publish_class(user, year_id, classroom_id, assessment_id):
    if not user.has_perm("school.publish_results"):
        raise PermissionDenied
    from .models import AnnualComponent
    if AnnualComponent.objects.filter(assessment_id=assessment_id).exists():
        raise ValidationError('سنجهٔ سالانه فقط با اطلاع‌نامهٔ سالانه نشر می‌شود.')
    assessment = Assessment.objects.select_for_update().get(
        pk=assessment_id, year_id=year_id
    )
    courses = list(
        Course.objects.filter(
            year_id=year_id, classroom_id=classroom_id
        ).select_related("subject")
    )
    sheets = list(
        GradeSheet.objects.select_for_update().filter(
            course__in=courses, assessment=assessment
        )
    )
    if (
        not courses
        or len(sheets) != len(courses)
        or any(s.state == "draft" for s in sheets)
    ):
        raise ValidationError("تمام مضامین باید برای بررسی ارسال و تکمیل شوند.")
    if all(s.state == "published" for s in sheets):
        raise ValidationError(
            "این نتایج قبلاً نشر شده است؛ برای اصلاح ابتدا جدول را باز کنید."
        )
    enrollments = list(
        Enrollment.objects.filter(
            year_id=year_id, classroom_id=classroom_id
        ).select_related("student", "year", "classroom")
    )
    if not enrollments:
        raise ValidationError("شاگرد ثبت‌نام‌شده در این صنف موجود نیست.")
    grades = {}
    for grade in Grade.objects.filter(
        enrollment__in=enrollments, course__in=courses, assessment=assessment
    ):
        grades.setdefault(grade.enrollment_id, {})[grade.course_id] = grade.marks
    policy = SchoolSettings.objects.first() or SchoolSettings()
    prepared = []
    for enrollment in enrollments:
        payload = calculate_result(
            courses, grades.get(enrollment.pk, {}), assessment, policy
        )
        payload.update(
            {
                "school": {
                    "name": policy.name,
                    "address": policy.address,
                    "phone": policy.phone,
                    "email": policy.email,
                    "print_details": policy.print_details,
                    "logo": policy.logo.name if policy.logo else "",
                },
                "student": {
                    "name": enrollment.student.name,
                    "last_name": enrollment.student.last_name,
                    "father_name": enrollment.student.father_name,
                    "admission_number": enrollment.student.admission_number,
                },
                "classroom": str(enrollment.classroom),
                "year": enrollment.year.name,
                "assessment": assessment.name,
            }
        )
        prepared.append((enrollment, payload))
    versions = dict(
        ResultPublication.objects.filter(
            enrollment__in=enrollments, assessment=assessment
        )
        .values("enrollment_id")
        .annotate(latest=Max("version"))
        .values_list("enrollment_id", "latest")
    )
    ResultPublication.objects.filter(
        enrollment__in=enrollments, assessment=assessment, current=True
    ).update(current=False)
    for enrollment, payload in prepared:
        ResultPublication.objects.create(
            enrollment=enrollment,
            assessment=assessment,
            version=versions.get(enrollment.pk, 0) + 1,
            payload=payload,
            published_by=user,
        )
    for sheet in sheets:
        sheet.state = "published"
        sheet.revision += 1
        sheet.save()
        GradeAudit.objects.create(sheet=sheet, actor=user, action="publish")
    return len(prepared)


def legacy_annual_result(enrollment):
    assessments = list(Assessment.objects.filter(year=enrollment.year))
    publications = {
        p.assessment_id: p
        for p in ResultPublication.objects.filter(enrollment=enrollment, current=True)
    }
    missing = [a.name for a in assessments if a.required and a.pk not in publications]
    if missing or not publications:
        return {"complete": False, "missing": missing or ["نتیجهٔ نشرشده موجود نیست"]}
    available = [a for a in assessments if a.pk in publications]
    courses = list(
        Course.objects.filter(
            year=enrollment.year, classroom=enrollment.classroom
        ).select_related("subject")
    )
    if not courses or not available:
        return {"complete": False, "missing": ["مضمون یا امتحان نشرشده موجود نیست"]}
    snapshots = {
        assessment.pk: {
            row.get("course_id", row["subject"]): row
            for row in publications[assessment.pk].payload["rows"]
        }
        for assessment in available
    }
    rows, total_weight, weighted_score = [], Decimal(0), Decimal(0)
    for course in courses:
        score, threshold, weight = Decimal(0), Decimal(0), Decimal(0)
        for assessment in available:
            row = snapshots[assessment.pk].get(course.pk) or snapshots[
                assessment.pk
            ].get(course.subject.name)
            if row is None:
                missing.append(f"{course.subject.name} / {assessment.name}")
                continue
            maximum = Decimal(row["maximum"])
            if maximum <= 0:
                raise ValidationError("حداکثر نمرهٔ نتیجهٔ نشرشده معتبر نیست.")
            score += Decimal(row["marks"]) / maximum * 100 * assessment.weight
            threshold += (
                assessment.passing_marks
                / assessment.max_marks
                * 100
                * assessment.weight
            )
            weight += assessment.weight
        if weight:
            percentage = score / weight
            passing_percentage = threshold / weight
            rows.append(
                {
                    "subject": course.subject.name,
                    "percentage": percentage.quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    ),
                    "passed": percentage >= passing_percentage,
                }
            )
            weighted_score += percentage * course.weight
            total_weight += course.weight
    if missing or not total_weight:
        return {"complete": False, "missing": missing or ["نمرات کافی موجود نیست"]}
    policy = SchoolSettings.objects.first() or SchoolSettings()
    percentage = (weighted_score / total_weight).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    passed = percentage >= policy.overall_pass_percentage and (
        not policy.require_all_subjects or all(row["passed"] for row in rows)
    )
    return {"complete": True, "percentage": percentage, "passed": passed, "rows": rows}


def annual_result(enrollment):
    from .models import AnnualPolicy, AnnualPublication
    if not AnnualPolicy.objects.filter(year_id=enrollment.year_id).exists():
        return {'complete': False, 'missing': ['قواعد سالانه برای این سال ثبت نشده است']}
    result = AnnualPublication.objects.filter(enrollment=enrollment, current=True).first()
    if not result:
        return {'complete': False, 'missing': ['نتیجهٔ سالانه هنوز نشر نشده است']}
    return {'complete': True, 'percentage': result.payload['percentage'], 'passed': result.payload['passed'], 'rows': result.payload['rows']}


@transaction.atomic
def promote_students(
    user, source_year, source_class, target_year, target_class, student_ids
):
    if not user.has_perm("school.manage_school"):
        raise PermissionDenied
    if target_year.start_date <= source_year.end_date:
        raise ValidationError("سال مقصد باید پس از پایان سال مبدأ باشد.")
    enrollments = list(
        Enrollment.objects.select_for_update().filter(
            year=source_year,
            classroom=source_class,
            pk__in=student_ids,
            status="active",
        )
    )
    if not student_ids or len(enrollments) != len(set(student_ids)):
        raise ValidationError("شاگردان انتخاب‌شده معتبر نیستند.")
    for previous in enrollments:
        if Enrollment.objects.filter(
            student=previous.student, year=target_year
        ).exists():
            raise ValidationError(f"{previous.student} قبلاً در سال مقصد شامل شده است.")
        Enrollment.objects.create(
            student=previous.student, year=target_year, classroom=target_class
        )
        previous.status = "promoted"
        previous.save()
    return len(enrollments)
