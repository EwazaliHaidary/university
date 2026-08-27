from multiprocessing import context
import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import redirect, render,get_object_or_404
from django.db.models import Q
from .models import  Student
from .forms import StudentForm
from django.core.paginator import Paginator
# Create your views here.

@login_required
@permission_required('students.view_student', raise_exception=True)
def Student_list(request):
    search = request.GET.get('search','')
    students = Student.objects.all()
    # search by many fields
    if search:
        search = Student.objects.filter(
            Q(name__icontains = search)|
            Q(father_name__icontains =search)|
            Q(last_name__icontains = search)|
            Q(phone__icontains = search)
        ) 
    paginator = Paginator(students,5)
    page_number = request.GET.get('page')
    seek_page = paginator.get_page(page_number)
  
    context = {
        'seek_page':seek_page,
        'search':search

    }
    return render(request,'student_list.html',context) 


# creating a function for adding a student

@login_required
@permission_required('students.add_student',raise_exception=True)
def add_student(request):
    if request.method == "POST":
        form = StudentForm(request.POST)
        if form.is_valid():
            form.save()
            name = request.POST.get("name")
            messages.success(request,f"شما موفقانه محصل {name}  را اضافه کردید")
            return  redirect('student_list')
    else:
        form = StudentForm()

    context = {
        "form":form
    }
    return render(request,'student_add.html', context)

# ادیت کردن
@login_required
@permission_required('students.change_student',raise_exception=True)
def studnet_update(request,id):
    student = get_object_or_404(Student,id=id)
    if request.method == "POST":
        form  = StudentForm(request.POST,
                            instance=student)
        if form.is_valid():
            form.save()
            name = request.POST.get('name')
            messages.success(request, f'ویرایش صورت گرفت  به این شخص :  {name} ')
            return redirect("student_list")
    else:
        form = StudentForm(instance=student)

    context ={
        'form': form
    }
    return render(request, 'student_update.html', context)



# حذف کردن 

@login_required

@permission_required('students.delete_student', raise_exception=True)
def student_delete(request, pk):
    student = get_object_or_404(Student, id=pk)
    
    if request.method == "POST":
        student_name = student.name  # ذخیره اسم قبل از حذف
        student.delete()
        messages.success(request, f'دانشجو {student_name} با موفقیت حذف شد.')
        return redirect("student_list")
    
    context = {'student': student}
    return render(request, 'student_delete.html', context)

