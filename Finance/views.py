import re
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from .models import TeacherSalaries, fee
from students .models import Student
from django.core.paginator import Paginator
from .forms import SalaryForm
from django.contrib import messages
from django.db.models import Sum
# Create your views here.


@login_required
@permission_required('Finance.view_finance',raise_exception=True)
def Salari_list(request):
    search_query = request.GET.get('search','')
    salary = TeacherSalaries.objects.all()

    if search_query:
        salary = salary.filter(teacher__name__icontains = search_query)

    pagination= Paginator(salary,3)
    page_number = request.GET.get('page')
    page = pagination.get_page(page_number)

    context = {
        'salary':salary,
        'page':page

    }
    return render(request,'teacher_salary_list.html',context)


# adding new pay salary in this model
@permission_required("Finance.add_finance",raise_exception=True)
@login_required
def Salary_add(request):
    if request.method == "POST":
        form = SalaryForm(request.POST)
        if form.is_valid():
            name = request.POST.get('teacher')
            form.save()
            messages.success(request,f"شما موفقانه معاش را اضافه کردید :  {name}")
            return redirect('teacher_salary_list')
    else:
        form = SalaryForm()

    context = {
        'form':form
    }
    return render(request,'teacher_salary_add.html',context)


@permission_required("Finance.change_finance",raise_exception=True)
@login_required
def Edit_salary(request, id):
    salary = get_object_or_404(TeacherSalaries,id = id)
    if request.method =="POST":
        form = SalaryForm(request.POST, instance=salary)
        if form.is_valid():
            form.save()
            messages.success(request, '<----- ویرایش موفقانه انجام شد ----->')
            return redirect('teacher_salary_list')

    else:
        form = SalaryForm(instance = salary)
    context = {
        'form':form
    }
    return render(request, 'update_salary.html',context)


#deleting view

@login_required
@permission_required('Finance.delete_finance',raise_exception=True)
def Delete_salary(request, pk):
    salary = get_object_or_404(TeacherSalaries, id = pk)
    if request.method == 'POST':
        salary.delete()
        messages.success(request, f"you have deleted the {pk} person successfully")
        return redirect('teacher_salary_list')
    context = {
        'salary':salary
    }
    return render(request, 'delete_salary.html',context)


    # view for paing fee
@login_required
def ListStudentFee(request):
    student_fee = fee.objects.select_related("student").prefetch_related()
    for Fee in student_fee:
        total_paid = Fee.payments.aggregate(
            total = Sum("amount")
        )["total"] or 0
        Fee.total_paid = total_paid
        Fee.remianing = Fee.total_fee - total_paid

        if total_paid == 0:
            Fee.status = "not paid still"
        elif total_paid > Fee.total_fee:
            Fee.status = "partial paid"
        else:
            Fee.status = "completed"
    context ={
        "student_fee": student_fee
    }
    return render(request, "fees_list.html", context)