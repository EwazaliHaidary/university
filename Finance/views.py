from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import PaymentForm, SalaryForm, StudentFees
from .models import TeacherSalaries, fee


@login_required
@permission_required('Finance.view_teachersalaries', raise_exception=True)
def Salari_list(request):
    search = request.GET.get('search', '').strip()
    salaries = TeacherSalaries.objects.select_related('teacher', 'academic_year')
    if search:
        salaries = salaries.filter(Q(teacher__name__icontains=search) | Q(teacher__last_name__icontains=search))
    page = Paginator(salaries, 30).get_page(request.GET.get('page'))
    return render(request, 'teacher_salary_list.html', {'page': page, 'search': search})


@login_required
@permission_required('Finance.add_teachersalaries', raise_exception=True)
def Salary_add(request):
    form = SalaryForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'معاش استاد ثبت شد.')
        return redirect('teacher_salary_list')
    return render(request, 'finance_form.html', {'form': form, 'title': 'ثبت معاش استاد'})


@login_required
@permission_required('Finance.change_teachersalaries', raise_exception=True)
def Edit_salary(request, id):
    salary = get_object_or_404(TeacherSalaries, pk=id)
    form = SalaryForm(request.POST or None, instance=salary)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'معاش اصلاح شد.')
        return redirect('teacher_salary_list')
    return render(request, 'finance_form.html', {'form': form, 'title': 'ویرایش معاش استاد'})


@login_required
def Delete_salary(request, pk):
    raise PermissionDenied('حذف سوابق معاش مجاز نیست.')


@login_required
@permission_required('Finance.view_fee', raise_exception=True)
def ListStudentFee(request):
    from school.models import AcademicYear
    charges = fee.objects.with_totals().select_related('student', 'academic_year')
    search = request.GET.get('search', '').strip()
    academic_year = request.GET.get('academic_year', '')
    if search:
        charges = charges.filter(Q(student__name__icontains=search) | Q(student__admission_number__icontains=search))
    if academic_year:
        charges = charges.filter(academic_year_id=academic_year) if academic_year.isdecimal() else charges.none()
    page = Paginator(charges, 30).get_page(request.GET.get('page'))
    return render(request, 'fees_list.html', {
        'page': page, 'student_fee': page, 'search': search,
        'years': AcademicYear.objects.all(), 'selected_year': academic_year,
    })


@login_required
@permission_required('Finance.add_fee', raise_exception=True)
def fee_add(request):
    form = StudentFees(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'فیس شاگرد ثبت شد.')
        return redirect('fees')
    return render(request, 'finance_form.html', {'form': form, 'title': 'ثبت فیس شاگرد'})


@login_required
@permission_required('Finance.view_fee', raise_exception=True)
def fee_detail(request, pk):
    charge = get_object_or_404(fee.objects.with_totals().select_related('student', 'academic_year'), pk=pk)
    payments = charge.payments.select_related('created_by') if request.user.has_perm('Finance.view_paingfee') else None
    return render(request, 'fee_detail.html', {'charge': charge, 'payments': payments})


@login_required
@permission_required(('Finance.add_paingfee', 'Finance.view_fee'), raise_exception=True)
def payment_add(request, pk):
    charge = get_object_or_404(fee.objects.with_totals().select_related('student'), pk=pk)
    form = PaymentForm(request.POST or None, charge=charge)
    if request.method == 'POST' and form.is_valid():
        payment = form.save(commit=False)
        payment.created_by = request.user
        try:
            payment.save()
        except ValidationError as error:
            form.add_error(None, '؛ '.join(error.messages))
        except (IntegrityError, OperationalError):
            form.add_error(None, 'پرداخت هم‌زمان ثبت شده است؛ صفحه را تازه کرده و دوباره بررسی کنید.')
        else:
            messages.success(request, 'پرداخت ثبت شد؛ رسید در تاریخچه محفوظ است.')
            return redirect('fee_detail', pk=pk)
    return render(request, 'finance_form.html', {'form': form, 'title': f'پرداخت فیس {charge.student}', 'charge': charge})
