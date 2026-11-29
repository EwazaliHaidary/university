from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Sum
from django.shortcuts import render

from Finance.forms import SalaryFilter
from Finance.models import TeacherSalaries


@login_required
@permission_required('Finance.view_teachersalaries', raise_exception=True)
def SalaryReport(request):
    form = SalaryFilter(request.GET)
    salaries = TeacherSalaries.objects.select_related('teacher', 'academic_year')
    if form.is_valid():
        for name in ('teacher', 'month', 'year', 'academic_year'):
            value = form.cleaned_data.get(name)
            if value:
                salaries = salaries.filter(**{name: value})
    else:
        salaries = salaries.none()
    return render(request, 'report.html', {
        'form': form, 'salary': salaries,
        'total_salary': salaries.aggregate(total=Sum('amount'))['total'] or 0,
    })
