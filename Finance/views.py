from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import ProtectedError, Q, Sum
from django.http import JsonResponse
import re
from django.shortcuts import get_object_or_404, redirect, render

from .forms import PaymentForm, SalaryForm, StudentFees, StudentPaymentForm, SalaryPaymentForm, FeeChargeForm
from .models import MONTH_CHOICES, TeacherSalaries, fee, paingFee


def _academic_fee_year(academic_year):
    from school.jalali import normalize_digits
    match = re.search(r'\d{4}', normalize_digits(academic_year.name))
    if not match or not 1200 <= int(match.group()) <= 2000:
        raise ValidationError('نام سال تعلیمی باید شامل سال هجری شمسی چهاررقمی باشد.')
    return int(match.group())


@login_required
@permission_required('Finance.view_teachersalaries', raise_exception=True)
def Salari_list(request):
    search = request.GET.get('search', '').strip()
    salaries = TeacherSalaries.objects.select_related('teacher', 'employee', 'academic_year')
    if search:
        salaries = salaries.filter(
            Q(teacher__name__icontains=search)
            | Q(teacher__last_name__icontains=search)
            | Q(employee__name__icontains=search)
            | Q(employee__last_name__icontains=search)
        )
    page = Paginator(salaries, 30).get_page(request.GET.get('page'))
    return render(request, 'teacher_salary_list.html', {'page': page, 'search': search})


@login_required
@permission_required('Finance.add_teachersalaries', raise_exception=True)
def Salary_add(request):
    form = SalaryPaymentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        salary = form.save()
        messages.success(request, 'معاش ثبت شد.')
        return redirect('salary_receipt', pk=salary.pk)
    return render(request, 'finance_form.html', {'form': form, 'title': 'ثبت پرداخت معاش'})


@login_required
@permission_required('Finance.change_teachersalaries', raise_exception=True)
def Edit_salary(request, id):
    salary = get_object_or_404(TeacherSalaries, pk=id)
    form = SalaryPaymentForm(request.POST or None, instance=salary)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'معاش اصلاح شد.')
        return redirect('salary_receipt', pk=salary.pk)
    return render(request, 'finance_form.html', {'form': form, 'title': 'ویرایش معاش استاد'})


@login_required
def Delete_salary(request, pk):
    salary = get_object_or_404(TeacherSalaries, pk=pk)
    if not request.user.has_perm('Finance.delete_teachersalaries'):
        raise PermissionDenied
    if request.method == 'POST':
        try:
            salary.delete()
            messages.success(request, 'پرداخت معاش حذف شد.')
            return redirect('teacher_salary_list')
        except (ValidationError, IntegrityError, ProtectedError) as exc:
            messages.error(request, f'حذف ممکن نیست: {exc}')
    return render(request, 'finance_confirm_delete.html', {'object': salary, 'cancel_url': 'teacher_salary_list'})


@login_required
@permission_required('Finance.view_teachersalaries', raise_exception=True)
def salary_receipt(request, pk):
    from school.models import SchoolSettings
    salary = get_object_or_404(TeacherSalaries.objects.select_related('teacher', 'employee', 'academic_year'), pk=pk)
    return render(request, 'salary_receipt.html', {'salary': salary, 'school': SchoolSettings.objects.first()})


@login_required
def salary_balance(request):
    if request.method != 'GET' or not request.user.has_perm('Finance.add_teachersalaries'):
        raise PermissionDenied
    from teacher.models import Teacher
    from Employee.models import Employee
    kind, payee_id = request.GET.get('kind'), request.GET.get('payee', '')
    month, year = request.GET.get('month', ''), request.GET.get('year', '')
    if kind not in ('teacher', 'employee') or not payee_id.isdecimal() or not year.isdecimal():
        return JsonResponse({'error': 'دوره معاش معتبر نیست.'}, status=400)
    model = Teacher if kind == 'teacher' else Employee
    payee = get_object_or_404(model, pk=payee_id, is_active=True)
    criteria = {'teacher': payee, 'employee': None} if kind == 'teacher' else {'teacher': None, 'employee': payee}
    paid = TeacherSalaries.objects.filter(**criteria, month=month, year=int(year)).aggregate(total=Sum('amount'))['total'] or 0
    base = getattr(payee, 'salary', 0) or 0
    remaining = max(base - paid, 0)
    return JsonResponse({'original': base, 'paid': paid, 'remaining': remaining, 'status': 'Unpaid' if paid == 0 else ('Partial' if remaining else 'Paid')})


@login_required
@permission_required('Finance.view_fee', raise_exception=True)
def ListStudentFee(request):
    from school.models import AcademicYear
    charges = fee.objects.with_totals().select_related('student', 'academic_year').order_by('-year', '-pay_date', '-pk')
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
def fee_add(request):
    if not (request.user.has_perm('Finance.add_fee') or request.user.has_perm('Finance.add_paingfee')):
        raise PermissionDenied
    form = StudentPaymentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                year = _academic_fee_year(data['year'])
                charge, _ = fee.objects.get_or_create(student=data['student'], month=data['month'], year=year, defaults={'fees': data['student'].fees, 'total_fee': data['student'].fees, 'academic_year': data['year']})
                payment = paingFee(student_fee=charge, amount=data['amount'], payment_date=data['payment_date'], note=data['note'], created_by=request.user)
                payment.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            return redirect('fee_receipt', pk=payment.pk)
    return render(request, 'finance_form.html', {'form': form, 'title': 'ثبت پرداخت فیس'})


@login_required
def fee_balance(request):
    if request.method != 'GET' or not (request.user.has_perm('Finance.add_fee') or request.user.has_perm('Finance.add_paingfee')):
        raise PermissionDenied
    from students.models import Student
    from school.models import AcademicYear
    student_id, month, year_id = request.GET.get('student', ''), request.GET.get('month', ''), request.GET.get('year', '')
    if not student_id.isdecimal() or not year_id.isdecimal() or month not in dict(MONTH_CHOICES):
        return JsonResponse({'error': 'اطلاعات دوره معتبر نیست.'}, status=400)
    student = get_object_or_404(Student, pk=student_id, status=Student.Status.ACTIVE)
    academic_year = get_object_or_404(AcademicYear, pk=year_id)
    try:
        year = _academic_fee_year(academic_year)
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages}, status=400)
    charge = fee.objects.with_totals().filter(student=student, month=month, year=year).first()
    original = charge.fees if charge else student.fees
    due = charge.total_fee if charge else original
    paid = charge.total_paid if charge else 0
    remaining = max(due - paid, 0)
    status = 'Unpaid' if paid == 0 else ('Partial' if remaining else 'Paid')
    return JsonResponse({'original_fee': original, 'total_paid': paid, 'remaining': remaining, 'status': status})


@login_required
@permission_required('Finance.view_fee', raise_exception=True)
def fee_detail(request, pk):
    charge = get_object_or_404(fee.objects.with_totals().select_related('student', 'academic_year'), pk=pk)
    payments = charge.payments.select_related('created_by') if request.user.has_perm('Finance.view_paingfee') else None
    return render(request, 'fee_detail.html', {'charge': charge, 'payments': payments})


@login_required
@permission_required('Finance.change_fee', raise_exception=True)
def fee_edit(request, pk):
    charge = get_object_or_404(fee, pk=pk)
    form = FeeChargeForm(request.POST or None, instance=charge)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
            messages.success(request, 'فیس اصلاح شد.')
            return redirect('fee_detail', pk=pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, 'finance_form.html', {'form': form, 'title': 'ویرایش فیس'})


@login_required
@permission_required('Finance.delete_fee', raise_exception=True)
def fee_delete(request, pk):
    charge = get_object_or_404(fee, pk=pk)
    if request.method == 'POST':
        try:
            charge.delete()
            messages.success(request, 'فیس حذف شد.')
            return redirect('fees')
        except (ProtectedError, ValidationError) as exc:
            messages.error(request, f'حذف ممکن نیست؛ پرداخت وابسته وجود دارد. {exc}')
    return render(request, 'finance_confirm_delete.html', {'object': charge, 'cancel_url': 'fees'})


@login_required
@permission_required('Finance.change_paingfee', raise_exception=True)
def payment_edit(request, pk):
    payment = get_object_or_404(paingFee.objects.select_related('student_fee'), pk=pk)
    form = PaymentForm(request.POST or None, instance=payment, charge=payment.student_fee)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
            messages.success(request, 'پرداخت اصلاح شد.')
            return redirect('fee_receipt', pk=pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, 'finance_form.html', {'form': form, 'title': 'ویرایش پرداخت'})


@login_required
@permission_required('Finance.delete_paingfee', raise_exception=True)
def payment_delete(request, pk):
    payment = get_object_or_404(paingFee, pk=pk)
    if request.method == 'POST':
        try:
            charge_id = payment.student_fee_id
            payment.delete()
            messages.success(request, 'پرداخت حذف شد.')
            return redirect('fee_detail', pk=charge_id)
        except (ProtectedError, ValidationError) as exc:
            messages.error(request, f'حذف ممکن نیست: {exc}')
    return render(request, 'finance_confirm_delete.html', {'object': payment, 'cancel_url': 'fee_detail', 'cancel_args': [payment.student_fee_id]})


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
            messages.success(request, 'پرداخت ثبت شد؛ بل اکنون آمادهٔ چاپ است.')
            return redirect('fee_receipt', pk=payment.pk)
    return render(request, 'finance_form.html', {'form': form, 'title': f'پرداخت فیس {charge.student}', 'charge': charge})


@login_required
@permission_required(('Finance.view_fee', 'Finance.view_paingfee'), raise_exception=True)
def fee_receipt(request, pk):
    from school.models import SchoolSettings

    payment = get_object_or_404(
        paingFee.objects.select_related(
            'student_fee__student', 'student_fee__academic_year', 'created_by',
        ),
        pk=pk,
    )
    charge = fee.objects.with_totals().get(pk=payment.student_fee_id)
    return render(request, 'fee_receipt.html', {
        'payment': payment,
        'charge': charge,
        'school': SchoolSettings.objects.first(),
    })
