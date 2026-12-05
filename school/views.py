from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import Count, Q, Sum, F
from django.forms import modelform_factory
from django.http import Http404
from django.http import HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    AttendanceFilterForm,
    FilterForm,
    PromotionForm,
    SchoolForm,
    SETUP_MODELS,
    AnnualPolicyForm,
    AnnualSubjectRuleForm,
)
from .models import (
    Attendance,
    Classroom,
    Course,
    Enrollment,
    Grade,
    GradeAudit,
    GradeSheet,
    ResultPublication,
    Subject,
    TeacherAssignment,
    TimetableEntry,
    Assessment,
    ANNUAL_COMPONENTS,
    AnnualPolicy,
    AnnualSubjectRule,
    AnnualComponent,
)
from .permissions import assigned_courses
from .services import (
    annual_result,
    promote_students,
    publish_class,
    reopen_sheet,
    save_grades,
)


def not_found(request, exception=None):
    return HttpResponseNotFound(render(request, "404.html").content)


@login_required
def dashboard(request):
    context = {}
    if request.user.has_perm("school.view_results") or request.user.has_perm(
        "school.manage_school"
    ):
        context["classes"] = (
            Enrollment.objects.values(
                "year__name", "classroom__grade", "classroom__section"
            )
            .annotate(total=Count("id"), active=Count("id", filter=Q(status="active")))
            .order_by("-year__name", "classroom__grade")
        )
        context["attendance_summary"] = Attendance.objects.values(
            "enrollment__year__name", "status"
        ).annotate(total=Count("id"))
        context["results_count"] = ResultPublication.objects.filter(
            current=True
        ).count()
        context["pending_count"] = GradeSheet.objects.filter(state="review").count()
        from students.models import Student

        context["unenrolled_count"] = (
            Student.objects.filter(status="active")
            .exclude(enrollments__year__is_active=True)
            .count()
        )
    if request.user.has_perm("Finance.view_fee"):
        from Finance.models import fee

        balances = fee.objects.with_totals().filter(total_fee__gt=F("paid_total"))
        context["outstanding"] = (
            balances.aggregate(total=Sum(F("total_fee") - F("paid_total")))["total"]
            or 0
        )
    return render(request, "school/dashboard.html", context)


@login_required
@permission_required("school.manage_school", raise_exception=True)
def setup_index(request):
    return render(
        request,
        "school/setup_index.html",
        {"items": [(key, value[1]) for key, value in SETUP_MODELS.items()]},
    )


@login_required
@permission_required("school.manage_school", raise_exception=True)
def setup(request, kind, pk=None):
    if kind not in SETUP_MODELS:
        raise Http404
    model, title = SETUP_MODELS[kind]
    instance = (
        get_object_or_404(model, pk=pk)
        if pk
        else (model.objects.first() if kind == "settings" else None)
    )
    form_class = modelform_factory(model, form=SchoolForm, fields="__all__")
    form = form_class(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
            messages.success(request, "معلومات ذخیره شد.")
            return redirect("school:setup", kind=kind)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(
                None,
                (
                    "ثبت ممکن نشد؛ رابطه یا دادهٔ تکراری را بررسی کنید."
                    if isinstance(exc, IntegrityError)
                    else exc
                ),
            )
    page = Paginator(model.objects.all().order_by("pk"), 30).get_page(
        request.GET.get("page")
    )
    return render(
        request,
        "school/setup.html",
        {"form": form, "title": title, "kind": kind, "page": page},
    )


@login_required
@permission_required('school.manage_school', raise_exception=True)
def annual_policy(request, pk=None):
    from .annual import save_policy
    instance = get_object_or_404(AnnualPolicy, pk=pk) if pk else None
    form = AnnualPolicyForm(request.POST or None, instance=instance)
    if instance:
        form.fields['year'].disabled = True
    if request.method == 'POST' and form.is_valid():
        try:
            policy = save_policy(request.user, form)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, exc if isinstance(exc, ValidationError) else 'برای این سال قبلاً قواعد ثبت شده است.')
        else:
            messages.success(request, 'قواعد نمره‌دهی ذخیره شد.')
            return redirect('school:annual_policy_edit', pk=policy.pk)
    policies = AnnualPolicy.objects.select_related('year').order_by('-year__start_date')
    return render(request, 'school/annual_policy.html', {'form': form, 'policy': instance, 'policies': policies})


@login_required
@permission_required('school.manage_school', raise_exception=True)
def annual_subject_rule(request, pk):
    from .annual import save_subject_rule
    policy = get_object_or_404(AnnualPolicy, pk=pk)
    subject_id = request.POST.get('subject') if request.method == 'POST' else request.GET.get('subject')
    instance = AnnualSubjectRule.objects.filter(policy=policy, subject_id=subject_id).first() if subject_id and subject_id.isdecimal() else None
    initial = {field: getattr(policy, field) for _, _, field in ANNUAL_COMPONENTS}
    initial['subject_pass'] = policy.subject_pass
    form = AnnualSubjectRuleForm(request.POST or None, instance=instance, initial=initial)
    form.instance.policy = policy
    form.fields['subject'].queryset = Subject.objects.filter(course__year=policy.year).distinct()
    if request.method == 'POST' and form.is_valid():
        try:
            save_subject_rule(request.user, policy.pk, form)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, exc if isinstance(exc, ValidationError) else 'قواعد این مضمون قبلاً ثبت شده است.')
        else:
            messages.success(request, 'قواعد مضمون ذخیره شد.')
            return redirect('school:annual_policy_edit', pk=policy.pk)
    return render(request, 'school/annual_rule.html', {'form': form, 'policy': policy})


@login_required
@permission_required('school.enter_grades', raise_exception=True)
def annual_grade_entry(request, course_id):
    from .annual import _limits, save_annual_grades
    course = get_object_or_404(Course.objects.select_related('year', 'classroom', 'subject'), pk=course_id)
    if course.pk not in assigned_courses(request.user):
        raise PermissionDenied
    policy = get_object_or_404(AnnualPolicy, year=course.year)
    error = None
    if request.method == 'POST':
        try:
            roster_ids = set(Enrollment.objects.filter(year=course.year, classroom=course.classroom).values_list('pk', flat=True))
            values = {key: {} for key, _, _ in ANNUAL_COMPONENTS}
            for field, value in request.POST.items():
                if field.startswith('mark_'):
                    _, enrollment_id, key = field.split('_', 2)
                    if key not in values or not enrollment_id.isdecimal() or int(enrollment_id) not in roster_ids:
                        raise PermissionDenied
                    values[key][int(enrollment_id)] = value
            if any(items and set(items) != roster_ids for items in values.values()):
                raise ValidationError('فهرست شاگردان تغییر کرده است؛ صفحه را تازه کنید.')
            revisions = {key: int(request.POST.get(f'revision_{key}', '-1')) for key, _, _ in ANNUAL_COMPONENTS}
            save_annual_grades(request.user, course.pk, values, revisions, submit=request.POST.get('action') == 'submit')
            messages.success(request, 'نمرات سالانه ذخیره شد.')
            return redirect('school:annual_grade_entry', course_id=course.pk)
        except (ValidationError, ValueError) as exc:
            error = '؛ '.join(exc.messages) if isinstance(exc, ValidationError) else 'دادهٔ ارسالی معتبر نیست.'
    component_map = {c.key: c for c in AnnualComponent.objects.filter(policy=policy, subject=course.subject).select_related('assessment')}
    sheets = {s.assessment_id: s for s in GradeSheet.objects.filter(course=course, assessment_id__in=[c.assessment_id for c in component_map.values()])}
    grade_values = {(g.enrollment_id, g.assessment_id): g.marks for g in Grade.objects.filter(course=course, assessment_id__in=[c.assessment_id for c in component_map.values()])}
    limits = _limits(policy, course.subject_id)
    columns = []
    for key, label, field in ANNUAL_COMPONENTS:
        component = component_map.get(key)
        sheet = sheets.get(component.assessment_id) if component else None
        columns.append({'key': key, 'label': label, 'maximum': getattr(limits, field), 'revision': sheet.revision if sheet else 0, 'sheet': sheet})
    rows = []
    for enrollment in Enrollment.objects.filter(year=course.year, classroom=course.classroom).select_related('student'):
        cells = []
        for column in columns:
            component = component_map.get(column['key'])
            value = grade_values.get((enrollment.pk, component.assessment_id)) if component else None
            if error:
                value = request.POST.get(f"mark_{enrollment.pk}_{column['key']}", value)
            cells.append({'key': column['key'], 'maximum': column['maximum'], 'value': '' if value is None else value,
                          'locked': column['sheet'] and column['sheet'].state != 'draft'})
        rows.append((enrollment, cells))
    return render(request, 'school/annual_entry.html', {'course': course, 'policy': policy, 'columns': columns, 'rows': rows,
        'locked': all(c['sheet'] and c['sheet'].state != 'draft' for c in columns), 'error': error})


@login_required
@permission_required('school.publish_results', raise_exception=True)
def annual_review(request):
    from .annual import publish_annual_class
    form = FilterForm(request.POST if request.method == 'POST' else request.GET or None)
    form.fields.pop('assessment')
    rows, student_rows = [], []
    if form.is_valid():
        year, classroom = form.cleaned_data['year'], form.cleaned_data['classroom']
        policy = AnnualPolicy.objects.filter(year=year).first()
        if request.method == 'POST':
            try:
                if not policy:
                    raise ValidationError('برای این سال قواعد نمره‌دهی ثبت نشده است.')
                if request.POST.get('action') == 'publish':
                    count = publish_annual_class(request.user, year.pk, classroom.pk, request.POST.get('reason', ''))
                    messages.success(request, f'اطلاع‌نامهٔ سالانهٔ {count} شاگرد نشر شد.')
                elif request.POST.get('action') == 'reopen':
                    sheet = get_object_or_404(GradeSheet, pk=request.POST.get('sheet'), course__year=year, course__classroom=classroom, assessment__annual_component__policy=policy)
                    reopen_sheet(request.user, sheet.pk, request.POST.get('reason', ''))
                    messages.success(request, 'بخش مورد نظر برای اصلاح باز شد.')
            except ValidationError as exc:
                form.add_error(None, exc)
        courses = list(Course.objects.filter(year=year, classroom=classroom).select_related('subject'))
        for course in courses:
            components = {c.key: c for c in AnnualComponent.objects.filter(policy=policy, subject=course.subject)} if policy else {}
            sheets = {s.assessment_id: s for s in GradeSheet.objects.filter(course=course, assessment_id__in=[c.assessment_id for c in components.values()])}
            rows.append((course, [{'label': label, 'sheet': sheets.get(components[key].assessment_id) if key in components else None} for key, label, _ in ANNUAL_COMPONENTS]))
        if policy:
            grade_map = {(g.enrollment_id, g.course_id, g.assessment.annual_component.key): g.marks for g in Grade.objects.filter(course__in=courses, assessment__annual_component__policy=policy).select_related('assessment__annual_component')}
            for enrollment in Enrollment.objects.filter(year=year, classroom=classroom).select_related('student'):
                subjects = [(course.subject.name, [(label, grade_map.get((enrollment.pk, course.pk, key))) for key, label, _ in ANNUAL_COMPONENTS]) for course in courses]
                student_rows.append((enrollment, subjects))
    return render(request, 'school/annual_review.html', {'form': form, 'rows': rows, 'student_rows': student_rows})


@login_required
@permission_required("school.enter_grades", raise_exception=True)
def grade_courses(request):
    courses = Course.objects.filter(
        pk__in=assigned_courses(request.user)
    ).select_related("year", "classroom", "subject")
    subjects = Subject.objects.filter(course__in=courses).distinct()
    classrooms = Classroom.objects.filter(course__in=courses).distinct()
    selected_subject = request.GET.get("subject", "")
    selected_class = request.GET.get("classroom", "")
    selected_assessment = request.GET.get("assessment", "")
    selected_courses = courses
    if selected_subject.isdecimal():
        selected_courses = selected_courses.filter(subject_id=selected_subject)
    if selected_class.isdecimal():
        selected_courses = selected_courses.filter(classroom_id=selected_class)
    assessments = (
        Assessment.objects.filter(year_id__in=selected_courses.values("year_id"), annual_component__isnull=True)
        .distinct()
        .select_related("year")
    )
    chosen = []
    if (
        selected_subject.isdecimal()
        and selected_class.isdecimal()
        and selected_assessment.isdecimal()
    ):
        assessment = assessments.filter(pk=int(selected_assessment)).first()
        if assessment:
            chosen = [
                (c, assessment.pk)
                for c in selected_courses.filter(
                    subject_id=selected_subject,
                    classroom_id=selected_class,
                    year=assessment.year,
                )
            ]
            if len(chosen) == 1:
                return redirect(
                    "school:grade_entry",
                    course_id=chosen[0][0].pk,
                    assessment_id=chosen[0][1],
                )
    return render(
        request,
        "school/grade_courses.html",
        {
            "courses": chosen,
            "subjects": subjects,
            "classrooms": classrooms,
            "assessments": assessments,
            "selected_subject": selected_subject,
            "selected_class": selected_class,
            "selected_assessment": selected_assessment,
            "annual_courses": courses.filter(year__annual_policy__isnull=False),
        },
    )


@login_required
@permission_required("school.enter_grades", raise_exception=True)
def grade_entry(request, course_id, assessment_id):
    course = get_object_or_404(
        Course.objects.select_related("year", "classroom", "subject"), pk=course_id
    )
    if course.pk not in assigned_courses(request.user):
        raise PermissionDenied
    assessment = get_object_or_404(Assessment, pk=assessment_id, year=course.year)
    if AnnualComponent.objects.filter(assessment=assessment).exists():
        raise Http404
    error = None
    if request.method == "POST":
        try:
            values = {
                int(key[5:]): value
                for key, value in request.POST.items()
                if key.startswith("mark_")
            }
            save_grades(
                request.user,
                course.pk,
                assessment.pk,
                values,
                int(request.POST.get("revision", "-1")),
                submit=request.POST.get("action") == "submit",
            )
            messages.success(request, "نمرات ذخیره شد.")
            return redirect(
                "school:grade_entry", course_id=course.pk, assessment_id=assessment.pk
            )
        except (ValidationError, ValueError) as exc:
            error = (
                "؛ ".join(exc.messages)
                if isinstance(exc, ValidationError)
                else "دادهٔ ارسالی معتبر نیست."
            )
    sheet = GradeSheet.objects.filter(course=course, assessment=assessment).first()
    grades = dict(
        Grade.objects.filter(course=course, assessment=assessment).values_list(
            "enrollment_id", "marks"
        )
    )
    rows = []
    for enrollment in Enrollment.objects.filter(
        year=course.year, classroom=course.classroom
    ).select_related("student"):
        value = (
            request.POST.get(f"mark_{enrollment.pk}", grades.get(enrollment.pk))
            if error
            else grades.get(enrollment.pk)
        )
        rows.append((enrollment, "" if value is None else value))
    return render(
        request,
        "school/grade_entry.html",
        {
            "course": course,
            "assessment": assessment,
            "sheet": sheet,
            "rows": rows,
            "error": error,
            "revision": sheet.revision if sheet else 0,
            "locked": sheet and sheet.state != "draft",
        },
    )


@login_required
@permission_required("school.publish_results", raise_exception=True)
def review_results(request):
    form = FilterForm(request.POST if request.method == "POST" else request.GET or None)
    sheets, roster = [], []
    if form.is_valid() and form.cleaned_data.get("assessment"):
        data = form.cleaned_data
        if request.method == "POST":
            try:
                if request.POST.get("action") == "publish":
                    count = publish_class(
                        request.user,
                        data["year"].pk,
                        data["classroom"].pk,
                        data["assessment"].pk,
                    )
                    messages.success(request, f"اطلاع‌نامهٔ {count} شاگرد نشر شد.")
                elif request.POST.get("action") == "reopen":
                    sheet = get_object_or_404(
                        GradeSheet,
                        pk=request.POST.get("sheet"),
                        course__year=data["year"],
                        course__classroom=data["classroom"],
                        assessment=data["assessment"],
                    )
                    reopen_sheet(request.user, sheet.pk, request.POST.get("reason", ""))
                    messages.success(request, "جدول برای اصلاح توسط استاد موظف باز شد.")
            except ValidationError as exc:
                form.add_error(None, exc)
        courses = list(
            Course.objects.filter(
                year=data["year"], classroom=data["classroom"]
            ).select_related("subject")
        )
        existing = {
            s.course_id: s
            for s in GradeSheet.objects.filter(
                course__in=courses, assessment=data["assessment"]
            )
        }
        sheets = [(course, existing.get(course.pk)) for course in courses]
        grades = {
            (g.enrollment_id, g.course_id): g.marks
            for g in Grade.objects.filter(
                course__in=courses, assessment=data["assessment"]
            )
        }
        for enrollment in Enrollment.objects.filter(
            year=data["year"], classroom=data["classroom"]
        ).select_related("student"):
            roster.append(
                (
                    enrollment,
                    [
                        (c.subject.name, grades.get((enrollment.pk, c.pk)))
                        for c in courses
                    ],
                )
            )
    return render(
        request,
        "school/review.html",
        {"form": form, "sheets": sheets, "roster": roster},
    )


def _attendance_allowed(user, year, classroom):
    return (
        user.has_perm("school.change_attendance")
        or TeacherAssignment.objects.filter(
            teacher__user=user,
            teacher__is_active=True,
            is_active=True,
            course__year=year,
            course__classroom=classroom,
        ).exists()
    )


@login_required
def attendance(request):
    if (
        not request.user.has_perm("school.change_attendance")
        and not assigned_courses(request.user).exists()
    ):
        raise PermissionDenied
    form = AttendanceFilterForm(
        request.POST if request.method == "POST" else request.GET or None
    )
    if not request.user.has_perm("school.change_attendance"):
        courses = Course.objects.filter(pk__in=assigned_courses(request.user))
        form.fields["year"].queryset = form.fields["year"].queryset.filter(
            pk__in=courses.values("year_id")
        )
        form.fields["classroom"].queryset = form.fields["classroom"].queryset.filter(
            pk__in=courses.values("classroom_id")
        )
    rows = []
    if form.is_valid():
        data = form.cleaned_data
        if not _attendance_allowed(request.user, data["year"], data["classroom"]):
            raise PermissionDenied
        roster = list(
            Enrollment.objects.filter(
                year=data["year"], classroom=data["classroom"], status="active"
            ).select_related("student", "year")
        )
        if request.method == "POST":
            try:
                with transaction.atomic():
                    list(Enrollment.objects.select_for_update().filter(pk__in=[e.pk for e in roster]).order_by('pk'))
                    allowed = {e.pk for e in roster}
                    submitted = {
                        int(key[7:]): value
                        for key, value in request.POST.items()
                        if key.startswith("status_")
                    }
                    if set(submitted) != allowed:
                        raise ValidationError("لست شاگردان تغییر کرده یا نامعتبر است.")
                    for enrollment in roster:
                        if submitted[enrollment.pk] not in dict(Attendance.STATUS):
                            raise ValidationError(
                                "وضعیت حاضری تمام شاگردان را مشخص کنید."
                            )
                        record, _ = Attendance.objects.get_or_create(
                            enrollment=enrollment,
                            date=data["date"],
                            defaults={
                                "status": submitted[enrollment.pk],
                                "recorded_by": request.user,
                            },
                        )
                        record.status = submitted[enrollment.pk]
                        record.recorded_by = request.user
                        record.save()
                messages.success(request, "حاضری ثبت شد.")
            except (ValidationError, ValueError) as exc:
                form.add_error(
                    None, exc if isinstance(exc, ValidationError) else "دادهٔ نامعتبر"
                )
        existing = dict(
            Attendance.objects.filter(
                enrollment__in=roster, date=data["date"]
            ).values_list("enrollment_id", "status")
        )
        absences = dict(
            Attendance.objects.filter(enrollment__in=roster, status="absent")
            .values("enrollment_id")
            .annotate(total=Count("pk"))
            .values_list("enrollment_id", "total")
        )
        rows = [(e, existing.get(e.pk, ""), absences.get(e.pk, 0)) for e in roster]
    return render(
        request,
        "school/attendance.html",
        {"form": form, "rows": rows, "statuses": Attendance.STATUS},
    )


@login_required
def timetable(request):
    entries = TimetableEntry.objects.select_related(
        "assignment__course__year",
        "assignment__course__classroom",
        "assignment__course__subject",
        "assignment__teacher",
    )
    if not request.user.has_perm("school.view_timetableentry"):
        entries = entries.filter(
            assignment__course_id__in=assigned_courses(request.user)
        )
        if not assigned_courses(request.user).exists():
            raise PermissionDenied
    return render(request, "school/timetable.html", {"entries": entries})


@login_required
@permission_required("school.manage_school", raise_exception=True)
def promotion(request):
    form = PromotionForm(
        request.POST if request.method == "POST" else request.GET or None
    )
    rows = []
    if form.is_valid():
        data = form.cleaned_data
        if request.method == "POST":
            try:
                count = promote_students(
                    request.user,
                    data["year"],
                    data["classroom"],
                    data["target_year"],
                    data["target_class"],
                    [int(pk) for pk in request.POST.getlist("students")],
                )
                messages.success(
                    request, f"{count} شاگرد به سال مقصد شامل شد؛ سوابق قبلی محفوظ است."
                )
            except (ValidationError, ValueError) as exc:
                form.add_error(
                    None, exc if isinstance(exc, ValidationError) else "انتخاب نامعتبر"
                )
        rows = [
            (e, annual_result(e))
            for e in Enrollment.objects.filter(
                year=data["year"], classroom=data["classroom"], status="active"
            ).select_related("student", "year")
        ]
    return render(request, "school/promotion.html", {"form": form, "rows": rows})


@login_required
@permission_required("school.publish_results", raise_exception=True)
def audit(request):
    rows = GradeAudit.objects.select_related(
        "actor",
        "enrollment__student",
        "sheet__course__subject",
        "sheet__course__classroom",
        "sheet__course__year",
        "sheet__assessment",
    )
    return render(
        request,
        "school/audit.html",
        {"page": Paginator(rows, 50).get_page(request.GET.get("page"))},
    )
