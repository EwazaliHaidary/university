from django.conf.locale import te
from django.shortcuts import render, redirect,get_object_or_404
from .models import Teacher
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q
from .forms import TeacherForm
from django.core.paginator import Paginator
from django.contrib import messages
# Create your views here.
@login_required 
@permission_required('teacher.view_teacher', raise_exception=True)
def dashboard(request):
    return render(request, 'dashboard.html')

@login_required
@permission_required('teacher.view_teacher', raise_exception=True)
def teacher_list(request):
    search = request.GET.get('search','')
    teachers = Teacher.objects.all()
    
    if search:
        teachers = Teacher.objects.filter(
            Q(name__icontains = search)|
            Q(last_name__icontains= search)|
            Q(phone__icontains = search)|
            Q(subject__icontains = search)
        )
                
    paginator = Paginator(teachers,5)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    context = {
        'page_obj': page_obj,
        'search':search
    }
    return render(request, 'teacher_list.html', context)


# creating a view for adding teacher or from for adding 
@login_required
@permission_required('teacher.add_teacher',raise_exception=True)
def addTeacher(request):
    if request.method == "POST":
        form = TeacherForm(request.POST, request.FILES)

        if form.is_valid():
            form.save()
            messages.success(request, 'شما موفقانه یک استاد اضافه کردید')
            return redirect('teacher_list')
    else:
        form = TeacherForm()

    context = {
        'form':form
    }

    return render(request, 'teacher_add.html',context)


@login_required
@permission_required('teacher.view_teacher',raise_exception=True)
def teacher_details(request,id):
    teacher = Teacher.objects.get(id = id)
    context = {
        'teacher':teacher
    }
    return render(request, 'teacher_details.html', context)


# creating a view for updating teacher or form for updating teacher
@login_required

@permission_required('teacher.change_teacher',raise_exception=True)
def teacher_update(request,id):
    teacher = get_object_or_404(Teacher, id =id)

    if request.method  == "POST":
        form = TeacherForm(request.POST,
                           request.FILES,
                           instance =teacher)
        if form.is_valid():
            form.save()
            messages.success(request, 'این کاربر موفقانه آپدیت شد')
            return redirect("teacher_list")
    else:
        form = TeacherForm(instance = teacher)

    context = {
        'form':form
    }
    return render(request,'teacher_update.html',context)

@login_required
@permission_required('teacher.delete_teacher',raise_exception=True)
def teacher_delete(request, id):
    teacher = get_object_or_404(Teacher, id = id)
    if request.method == "POST":
        teacher.delete()
        messages.success(request, 'شخص مورد نظر موفقانه حذف شد')
        return redirect("teacher_list")
    context = {
        "teacher":teacher
    }

    return render(request,'teacher_delete.html', context)
    
