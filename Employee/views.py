from django.shortcuts import render, redirect,get_object_or_404
from django.contrib.auth.decorators import login_required, permission_required
from .models import Employee
from django.db.models import Q
from django.core.paginator import Paginator
from .forms import EmployeeForm


@login_required
@permission_required('Employee.view_employee', raise_exception=True)
def employee_list(request):
    search = request.GET.get('search','')
    employees = Employee.objects.all()

    if search:
        employees = Employee.objects.filter(
            Q(name__icontains = search)|
            Q(last_name__icontains = search)|
            Q(phone__icontains  = search)|
            Q(current_address__icontains = search)
        )
    paginator = Paginator(employees, 6)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'search':search,
        'page_obj': page_obj
    }
    return render(request,'employee_list.html', context)
@login_required
@permission_required('Employee.view_employee', raise_exception=True)
def Employee_details(request,id):
    employee = get_object_or_404(Employee, id=id)
    context = {
        'employee':employee
    }
    return render(request, 'employee_details.html', context)


@login_required
@permission_required('Employee.add_employee', raise_exception=True)
def Employee_add(request):
    if request.method == "POST":
        form = EmployeeForm(request.POST, request.FILES)

        if form.is_valid():
            form.save()
            return redirect('employee_list')
    else:
        form = EmployeeForm()

    context = {
        'form':form
    }
    return  render(request,'employee_add.html',context)

@login_required
@permission_required('Employee.change_employee', raise_exception=True)
def Employee_update(request,id):
    employee = get_object_or_404(Employee, id =id)
    if request.method == "POST":
        form = EmployeeForm(request.POST,
                            request.FILES,
                            instance = employee)
        if form.is_valid():
            form.save()
            return redirect('employee_list')
    else:
        form = EmployeeForm(instance = employee)
        
    context = {
        'form': form
    }
    return render(request, 'employee_update.html', context)


@login_required
@permission_required('Employee.change_employee', raise_exception=True)
def Employee_delete(request, id):
    employee = get_object_or_404(Employee, id = id)

    if request.method == "POST":
        employee.is_active = False
        employee.save(update_fields=['is_active'])
        return redirect('employee_list')
    context = {
        'employee':employee
    }
    return render(request, 'employee_delete.html', context)
