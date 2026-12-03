from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Sum
from django.shortcuts import render

from Finance.forms import SalaryFilter
from Finance.models import TeacherSalaries, current_shamsi_year, fee
from students.models import Student

from .forms import FeeReportFilter


@login_required
@permission_required("Finance.view_teachersalaries", raise_exception=True)
def SalaryReport(request):
    form = SalaryFilter(request.GET)
    salaries = TeacherSalaries.objects.filter(voided_at__isnull=True).select_related(
        "teacher", "employee", "academic_year"
    )
    if form.is_valid():
        for name in ("teacher", "employee", "month", "year", "academic_year"):
            value = form.cleaned_data.get(name)
            if value:
                salaries = salaries.filter(**{name: value})
    else:
        salaries = salaries.none()
    return render(
        request,
        "report.html",
        {
            "form": form,
            "salary": salaries,
            "total_salary": salaries.aggregate(total=Sum("amount"))["total"] or 0,
        },
    )


@login_required
@permission_required("Finance.view_fee", raise_exception=True)
def FeeReport(request):
    data = request.GET.copy()
    if not data.get("year"):
        data["year"] = str(current_shamsi_year())
    form = FeeReportFilter(data)
    rows = []
    totals = {"base": 0, "expected": 0, "paid": 0, "unpaid": 0, "credit": 0}

    if form.is_valid():
        filters = {"year": form.cleaned_data["year"]}
        academic_year = form.cleaned_data.get("academic_year")
        month = form.cleaned_data.get("month")
        if academic_year:
            filters["academic_year"] = academic_year
        if month:
            filters["month"] = month

        charges = (
            fee.objects.with_totals()
            .filter(**filters)
            .values(
                "student_id",
                "total_fee",
                "paid_total",
                "period_needs_review",
            )
        )
        charge_data = {}
        for charge in charges:
            summary = charge_data.setdefault(
                charge["student_id"],
                {
                    "count": 0,
                    "expected": 0,
                    "paid": 0,
                    "unpaid": 0,
                    "credit": 0,
                    "review": False,
                },
            )
            summary["count"] += 1
            summary["expected"] += charge["total_fee"]
            summary["paid"] += charge["paid_total"]
            summary["unpaid"] += max(charge["total_fee"] - charge["paid_total"], 0)
            summary["credit"] += max(charge["paid_total"] - charge["total_fee"], 0)
            summary["review"] |= charge["period_needs_review"]

        period_months = 1 if month else 12
        for student in Student.objects.filter(status=Student.Status.ACTIVE).order_by(
            "name", "pk"
        ):
            summary = charge_data.get(
                student.pk,
                {
                    "count": 0,
                    "expected": 0,
                    "paid": 0,
                    "unpaid": 0,
                    "credit": 0,
                    "review": False,
                },
            )
            missing_months = (
                0 if academic_year else max(period_months - summary["count"], 0)
            )
            base_total = student.fees * (
                summary["count"] if academic_year else period_months
            )
            expected = summary["expected"] + student.fees * missing_months
            unpaid = summary["unpaid"] + student.fees * missing_months
            row = {
                "student": student,
                "monthly_fee": student.fees,
                "base_total": base_total,
                "expected": expected,
                "paid": summary["paid"],
                "unpaid": unpaid,
                "credit": summary["credit"],
                "needs_review": summary["review"],
                "registered_months": summary["count"],
            }
            rows.append(row)
            for key in totals:
                totals[key] += row["base_total" if key == "base" else key]

    return render(
        request,
        "fee_report.html",
        {
            "form": form,
            "rows": rows,
            "totals": totals,
            "academic_year_filter": bool(
                form.is_valid() and form.cleaned_data.get("academic_year")
            ),
            "period_label": (
                form.cleaned_data.get("month")
                if form.is_valid() and form.cleaned_data.get("month")
                else "سالانه"
            ),
        },
    )
