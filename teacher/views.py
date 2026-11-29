from django.shortcuts import render, redirect,get_object_or_404
from .models import Teacher
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q
from .forms import TeacherForm
from django.core.paginator import Paginator
from django.contrib import messages
from django.contrib.auth import get_user_model
@login_required 
@permission_required('teacher.view_teacher', raise_exception=True)
def dashboard(request):
    return redirect('school:dashboard')

@login_required
@permission_required('teacher.view_teacher', raise_exception=True)
def teacher_list(request):
    search = request.GET.get('search','')
    teachers = Teacher.objects.select_related('user').all()
    
    if search:
        teachers = teachers.filter(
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


@login_required
@permission_required('teacher.add_teacher',raise_exception=True)
def addTeacher(request):
    if request.method == "POST":
        form = TeacherForm(request.POST, request.FILES, actor=request.user)

        if form.is_valid():
            form.save()
            messages.success(request, 'شما موفقانه یک استاد اضافه کردید')
            return redirect('teacher_list')
    else:
        selected_user = None
        if request.GET.get('user', '').isdecimal():
            selected_user = get_user_model().objects.filter(pk=request.GET['user'], is_active=True).first()
        form = TeacherForm(actor=request.user, selected_user=selected_user)

    context = {
        'form':form
    }

    return render(request, 'teacher_add.html',context)


@login_required
@permission_required('teacher.view_teacher',raise_exception=True)
def teacher_details(request,id):
    teacher = get_object_or_404(Teacher, id=id)
    context = {
        'teacher':teacher
    }
    return render(request, 'teacher_details.html', context)


@login_required

@permission_required('teacher.change_teacher',raise_exception=True)
def teacher_update(request,id):
    teacher = get_object_or_404(Teacher, id =id)

    if request.method  == "POST":
        form = TeacherForm(request.POST,
                           request.FILES,
                           instance=teacher, actor=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'این کاربر موفقانه آپدیت شد')
            return redirect("teacher_list")
    else:
        form = TeacherForm(instance=teacher, actor=request.user)

    context = {
        'form':form
    }
    return render(request,'teacher_update.html',context)

@login_required
@permission_required('teacher.change_teacher',raise_exception=True)
def teacher_delete(request, id):
    teacher = get_object_or_404(Teacher, id = id)
    if request.method == "POST":
        teacher.is_active = False
        teacher.save(update_fields=['is_active'])
        messages.success(request, 'استاد غیرفعال شد؛ سوابق او محفوظ است.')
        return redirect("teacher_list")
    context = {
        "teacher":teacher
    }

    return render(request,'teacher_delete.html', context)
    
