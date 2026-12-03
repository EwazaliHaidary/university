from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import ProtectedError, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    PaymentForm,
    SalaryForm,
    StudentFees,
    StudentPaymentForm,
    SalaryPaymentForm,
    FeeChargeForm,
    VoidPaymentForm,
    SalaryReconciliationForm,
    FeeAdjustmentForm,
)
from .models import (
    MONTH_CHOICES,
    SalaryPeriodReconciliation,
    TeacherSalaries,
    fee,
    paingFee,
    salary_period_base,
)
from .services import (
    void_payment,
    confirm_fee_period,
    reconcile_salary_period,
    adjust_fee,
)


@login_required
@permission_required("Finance.view_teachersalaries", raise_exception=True)
def Salari_list(request):
    search = request.GET.get("search", "").strip()
    salaries = TeacherSalaries.objects.select_related(
        "teacher", "employee", "academic_year"
    )
    if search:
        salaries = salaries.filter(
            Q(teacher__name__icontains=search)
            | Q(teacher__last_name__icontains=search)
            | Q(employee__name__icontains=search)
            | Q(employee__last_name__icontains=search)
        )
    page = Paginator(salaries, 30).get_page(request.GET.get("page"))
    reconciliations = {
        (item.teacher_id, item.employee_id, item.month, item.year): item
        for item in SalaryPeriodReconciliation.objects.select_related("actor")
    }
    for salary in page:
        salary.period_reconciliation = reconciliations.get(
            (salary.teacher_id, salary.employee_id, salary.month, salary.year)
        )
    return render(request, "teacher_salary_list.html", {"page": page, "search": search})


@login_required
@permission_required("Finance.add_teachersalaries", raise_exception=True)
def Salary_add(request):
    form = SalaryPaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        salary = form.save(commit=False)
        salary.created_by = request.user
        try:
            salary.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        except (IntegrityError, OperationalError):
            form.add_error(
                None,
                "این درخواست قبلاً ثبت شده یا هم‌زمانی رخ داده است؛ مانده را بررسی کنید.",
            )
        else:
            messages.success(request, "معاش ثبت شد.")
            return redirect("salary_receipt", pk=salary.pk)
    return render(
        request, "finance_form.html", {"form": form, "title": "ثبت پرداخت معاش"}
    )


@login_required
@permission_required("Finance.change_teachersalaries", raise_exception=True)
def Edit_salary(request, id):
    return _void(
        request, get_object_or_404(TeacherSalaries, pk=id), "teacher_salary_list"
    )


@login_required
def Delete_salary(request, pk):
    salary = get_object_or_404(TeacherSalaries, pk=pk)
    if not request.user.has_perm("Finance.change_teachersalaries"):
        raise PermissionDenied
    return _void(request, salary, "teacher_salary_list")


@login_required
@permission_required("Finance.view_teachersalaries", raise_exception=True)
def salary_receipt(request, pk):
    from school.models import SchoolSettings

    salary = get_object_or_404(
        TeacherSalaries.objects.select_related("teacher", "employee", "academic_year"),
        pk=pk,
    )
    return render(
        request,
        "salary_receipt.html",
        {"salary": salary, "school": SchoolSettings.objects.first()},
    )


@login_required
def salary_balance(request):
    if request.method != "GET" or not request.user.has_perm(
        "Finance.add_teachersalaries"
    ):
        raise PermissionDenied
    from teacher.models import Teacher
    from Employee.models import Employee

    kind, payee_id = request.GET.get("kind"), request.GET.get("payee", "")
    month, year = request.GET.get("month", ""), request.GET.get("year", "")
    if (
        kind not in ("teacher", "employee")
        or not payee_id.isdecimal()
        or not year.isdecimal()
        or not 1200 <= int(year) <= 2000
        or month not in dict(MONTH_CHOICES)
    ):
        return JsonResponse({"error": "دوره معاش معتبر نیست."}, status=400)
    model = Teacher if kind == "teacher" else Employee
    payee = get_object_or_404(model, pk=payee_id, is_active=True)
    criteria = (
        {"teacher": payee, "employee": None}
        if kind == "teacher"
        else {"teacher": None, "employee": payee}
    )
    entries = TeacherSalaries.objects.filter(**criteria, month=month, year=int(year))
    paid = (
        entries.filter(voided_at__isnull=True).aggregate(total=Sum("amount"))["total"]
        or 0
    )
    try:
        base = salary_period_base(entries, payee)
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages}, status=409)
    remaining = max(base - paid, 0)
    return JsonResponse(
        {
            "original": base,
            "paid": paid,
            "remaining": remaining,
            "status": "Unpaid" if paid == 0 else ("Partial" if remaining else "Paid"),
        }
    )


@login_required
@permission_required("Finance.change_teachersalaries", raise_exception=True)
def salary_reconcile(request, pk):
    salary = get_object_or_404(TeacherSalaries, pk=pk)
    form = SalaryReconciliationForm(request.POST or None)
    form.fields["reason"].label = "مدرک و دلیل تطبیق"
    if request.method == "POST" and form.is_valid():
        try:
            reconcile_salary_period(
                actor=request.user,
                salary=salary,
                base=form.cleaned_data["base"],
                reason=form.cleaned_data["reason"],
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        except IntegrityError:
            form.add_error(None, "این دوره قبلاً تطبیق شده است.")
        else:
            return redirect("teacher_salary_list")
    return render(
        request,
        "finance_form.html",
        {"form": form, "title": f"تطبیق معاش قدیمی {salary}"},
    )


@login_required
@permission_required("Finance.view_fee", raise_exception=True)
def ListStudentFee(request):
    from school.models import AcademicYear

    charges = (
        fee.objects.with_totals()
        .select_related("student", "academic_year")
        .order_by("-year", "-pay_date", "-pk")
    )
    search = request.GET.get("search", "").strip()
    academic_year = request.GET.get("academic_year", "")
    if search:
        charges = charges.filter(
            Q(student__name__icontains=search)
            | Q(student__admission_number__icontains=search)
        )
    if academic_year:
        charges = (
            charges.filter(academic_year_id=academic_year)
            if academic_year.isdecimal()
            else charges.none()
        )
    page = Paginator(charges, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "fees_list.html",
        {
            "page": page,
            "student_fee": page,
            "search": search,
            "years": AcademicYear.objects.all(),
            "selected_year": academic_year,
        },
    )


@login_required
def fee_add(request):
    if not request.user.has_perm("Finance.add_paingfee"):
        raise PermissionDenied
    initial = {
        key: request.GET.get(key)
        for key in ("student", "month", "year", "academic_year")
        if request.GET.get(key)
    }
    form = StudentPaymentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                from students.models import Student

                student = Student.objects.select_for_update().get(pk=data["student"].pk)
                if student.status != Student.Status.ACTIVE:
                    raise ValidationError("شاگرد دیگر فعال نیست.")
                charge, created = fee.objects.get_or_create(
                    student=student,
                    month=data["month"],
                    year=data["year"],
                    defaults={
                        "fees": student.fees,
                        "total_fee": student.fees,
                        "academic_year": data["academic_year"],
                    },
                )
                if (
                    not created
                    and data["academic_year"]
                    and charge.academic_year_id != data["academic_year"].pk
                ):
                    raise ValidationError(
                        "سال تعلیمی انتخاب‌شده با فیس ثبت‌شده یکسان نیست؛ ابتدا سابقه را بررسی کنید."
                    )
                payment = paingFee(
                    student_fee=charge,
                    amount=data["amount"],
                    payment_date=data["payment_date"],
                    note=data["note"],
                    created_by=request.user,
                    submission_id=data["submission_id"],
                )
                payment.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        except (IntegrityError, OperationalError):
            form.add_error(
                None, "ثبت هم‌زمان انجام شده است؛ مانده را دوباره بررسی کنید."
            )
        else:
            return redirect("fee_receipt", pk=payment.pk)
    return render(
        request, "finance_form.html", {"form": form, "title": "ثبت پرداخت فیس"}
    )


@login_required
def fee_balance(request):
    if request.method != "GET" or not request.user.has_perm("Finance.add_paingfee"):
        raise PermissionDenied
    from students.models import Student

    student_id, month, year_id = (
        request.GET.get("student", ""),
        request.GET.get("month", ""),
        request.GET.get("year", ""),
    )
    if (
        not student_id.isdecimal()
        or not year_id.isdecimal()
        or not 1200 <= int(year_id) <= 2000
        or month not in dict(MONTH_CHOICES)
    ):
        return JsonResponse({"error": "اطلاعات دوره معتبر نیست."}, status=400)
    student = get_object_or_404(Student, pk=student_id, status=Student.Status.ACTIVE)
    charge = (
        fee.objects.with_totals()
        .filter(student=student, month=month, year=int(year_id))
        .first()
    )
    if charge and charge.period_needs_review:
        return JsonResponse(
            {"error": "دورهٔ قدیمی ابتدا به بررسی مسئول نیاز دارد."}, status=409
        )
    original = charge.fees if charge else student.fees
    due = charge.total_fee if charge else original
    paid = charge.total_paid if charge else 0
    remaining = max(due - paid, 0)
    status = "Unpaid" if paid == 0 else ("Partial" if remaining else "Paid")
    return JsonResponse(
        {
            "original_fee": original,
            "total_paid": paid,
            "remaining": remaining,
            "status": status,
        }
    )


@login_required
@permission_required("Finance.view_fee", raise_exception=True)
def fee_detail(request, pk):
    charge = get_object_or_404(
        fee.objects.with_totals().select_related("student", "academic_year"), pk=pk
    )
    payments = (
        charge.payments.select_related("created_by")
        if request.user.has_perm("Finance.view_paingfee")
        else None
    )
    return render(request, "fee_detail.html", {"charge": charge, "payments": payments})


@login_required
@permission_required("Finance.change_fee", raise_exception=True)
def fee_confirm_period(request, pk):
    charge = get_object_or_404(fee, pk=pk)
    form = VoidPaymentForm(request.POST or None)
    form.fields["reason"].label = "مدرک یا دلیل تأیید دوره"
    if request.method == "POST" and form.is_valid():
        try:
            confirm_fee_period(
                actor=request.user, charge=charge, reason=form.cleaned_data["reason"]
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            return redirect("fee_detail", pk=pk)
    return render(
        request,
        "finance_form.html",
        {"form": form, "title": f"تأیید دورهٔ قدیمی {charge}"},
    )


@login_required
@permission_required("Finance.change_fee", raise_exception=True)
def fee_edit(request, pk):
    charge = get_object_or_404(fee, pk=pk)
    form = FeeAdjustmentForm(
        request.POST or None, initial={"new_total": charge.total_fee}
    )
    form.fields["reason"].label = "دلیل و مدرک اصلاح"
    if request.method == "POST" and form.is_valid():
        try:
            adjust_fee(
                actor=request.user,
                charge=charge,
                new_total=form.cleaned_data["new_total"],
                reason=form.cleaned_data["reason"],
            )
            messages.success(request, "اصلاح فیس با سابقه ثبت شد.")
            return redirect("fee_detail", pk=pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request, "finance_form.html", {"form": form, "title": "اصلاح فیس با ثبت دلیل"}
    )


@login_required
@permission_required("Finance.delete_fee", raise_exception=True)
def fee_delete(request, pk):
    charge = get_object_or_404(fee, pk=pk)
    if request.method == "POST":
        try:
            charge.delete()
            messages.success(request, "فیس حذف شد.")
            return redirect("fees")
        except (ProtectedError, ValidationError) as exc:
            messages.error(request, f"حذف ممکن نیست؛ پرداخت وابسته وجود دارد. {exc}")
    return render(
        request, "finance_confirm_delete.html", {"object": charge, "cancel_url": "fees"}
    )


@login_required
@permission_required("Finance.change_paingfee", raise_exception=True)
def payment_edit(request, pk):
    return _void(request, get_object_or_404(paingFee, pk=pk), "fees")


@login_required
@permission_required("Finance.change_paingfee", raise_exception=True)
def payment_delete(request, pk):
    return _void(request, get_object_or_404(paingFee, pk=pk), "fees")


def _void(request, payment, cancel_url):
    form = VoidPaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            void_payment(
                actor=request.user, payment=payment, reason=form.cleaned_data["reason"]
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        except (IntegrityError, OperationalError):
            form.add_error(None, "خطای هم‌زمانی؛ دوباره بررسی کنید.")
        else:
            messages.success(
                request,
                "پرداخت با ثبت دلیل باطل شد. در صورت نیاز پرداخت درست را جداگانه ثبت کنید.",
            )
            return redirect(cancel_url)
    return render(
        request,
        "finance_void.html",
        {"form": form, "payment": payment, "cancel_url": cancel_url},
    )


@login_required
@permission_required(("Finance.add_paingfee", "Finance.view_fee"), raise_exception=True)
def payment_add(request, pk):
    charge = get_object_or_404(
        fee.objects.with_totals().select_related("student"), pk=pk
    )
    form = PaymentForm(request.POST or None, charge=charge)
    if request.method == "POST" and form.is_valid():
        payment = form.save(commit=False)
        payment.created_by = request.user
        try:
            payment.save()
        except ValidationError as error:
            form.add_error(None, "؛ ".join(error.messages))
        except (IntegrityError, OperationalError):
            form.add_error(
                None,
                "پرداخت هم‌زمان ثبت شده است؛ صفحه را تازه کرده و دوباره بررسی کنید.",
            )
        else:
            messages.success(request, "پرداخت ثبت شد؛ بل اکنون آمادهٔ چاپ است.")
            return redirect("fee_receipt", pk=payment.pk)
    return render(
        request,
        "finance_form.html",
        {"form": form, "title": f"پرداخت فیس {charge.student}", "charge": charge},
    )


@login_required
@permission_required(
    ("Finance.view_fee", "Finance.view_paingfee"), raise_exception=True
)
def fee_receipt(request, pk):
    from school.models import SchoolSettings

    payment = get_object_or_404(
        paingFee.objects.select_related(
            "student_fee__student",
            "student_fee__academic_year",
            "created_by",
        ),
        pk=pk,
    )
    charge = fee.objects.with_totals().get(pk=payment.student_fee_id)
    return render(
        request,
        "fee_receipt.html",
        {
            "payment": payment,
            "charge": charge,
            "school": SchoolSettings.objects.first(),
        },
    )
