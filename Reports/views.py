from django.shortcuts import render
from Finance.models import TeacherSalaries
from teacher.models import Teacher
from django.db.models import Sum
from django.contrib.auth.decorators import login_required, permission_required
# Create your views here.
@login_required
@permission_required("Reports.view_reports", raise_exception=True)
def SalaryReport(request):
    salary = TeacherSalaries.objects.select_related("teacher").all()

    # taking filters from user url
    teacher = request.GET.get("teacher")
    month = request.GET.get("month")
    year = request.GET.get("year")

    if teacher:
        salary = salary.filter(teacher = teacher)

    if month:
        month = salary.filter(month = month)

    if year:
        salary = salary.filter(year = year)

    total_salary = salary.aggregate(total = Sum("amount"))

    context = {
        "salary": salary,
        "teacher":Teacher.objects.all(),
        "total_salary":total_salary["total"],
    }

    return render(request, "report.html",context)

