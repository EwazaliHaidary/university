import mimetypes

from django.contrib.auth.decorators import login_required, permission_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from Employee.models import Employee
from teacher.models import Teacher
from .models import SchoolSettings


def _image(field):
    if not field:
        raise Http404
    try:
        stream = field.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404
    content_type = mimetypes.guess_type(field.name)[0] or "application/octet-stream"
    response = FileResponse(stream, content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@permission_required("teacher.view_teacher", raise_exception=True)
@require_GET
def teacher_photo(request, pk):
    return _image(get_object_or_404(Teacher, pk=pk).photo)


@login_required
@permission_required("Employee.view_employee", raise_exception=True)
@require_GET
def employee_photo(request, pk):
    return _image(get_object_or_404(Employee, pk=pk).photo)


@login_required
@require_GET
def school_logo(request):
    return _image(get_object_or_404(SchoolSettings, pk=1).logo)
