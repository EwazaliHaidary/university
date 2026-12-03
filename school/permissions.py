from .models import TeacherAssignment


def assigned_courses(user):
    return TeacherAssignment.objects.filter(
        teacher__user=user, teacher__is_active=True, is_active=True
    ).values_list("course_id", flat=True)


def can_view_report(user, publication):
    if not user.is_authenticated:
        return False
    if user.has_perm("school.view_results") or user.has_perm("school.publish_results"):
        return True
    return TeacherAssignment.objects.filter(
        teacher__user=user,
        teacher__is_active=True,
        is_active=True,
        course__year_id=publication.enrollment.year_id,
        course__classroom_id=publication.enrollment.classroom_id,
    ).exists()
