from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import StudentForm
from .models import Student


@login_required
@permission_required("students.view_student", raise_exception=True)
def Student_list(request):
    search = request.GET.get("search", "").strip()
    students = Student.objects.all()
    if search:
        students = students.filter(
            Q(name__icontains=search)
            | Q(father_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(phone__icontains=search)
            | Q(admission_number__icontains=search)
            | Q(guardian_phone__icontains=search)
        )
    page = Paginator(students, 20).get_page(request.GET.get("page"))
    return render(request, "student_list.html", {"seek_page": page, "search": search})


@login_required
@permission_required("students.add_student", raise_exception=True)
def add_student(request):
    form = StudentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        student = form.save()
        messages.success(
            request, f"شاگرد با نمبر اساس {student.admission_number} ثبت شد."
        )
        return redirect("student_list")
    return render(request, "student_add.html", {"form": form})


@login_required
@permission_required("students.change_student", raise_exception=True)
def studnet_update(request, id):
    student = get_object_or_404(Student, pk=id)
    form = StudentForm(request.POST or None, instance=student)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "معلومات شاگرد اصلاح شد.")
        return redirect("student_list")
    return render(request, "student_update.html", {"form": form, "student": student})


@login_required
@permission_required("students.change_student", raise_exception=True)
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        student.status = Student.Status.INACTIVE
        student.save(update_fields=["status"])
        messages.success(request, "شاگرد غیرفعال شد؛ سوابق او محفوظ است.")
        return redirect("student_list")
    return render(request, "student_delete.html", {"student": student})
