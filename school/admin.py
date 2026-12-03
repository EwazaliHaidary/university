from django.contrib import admin

from .models import (
    AcademicYear,
    Assessment,
    Attendance,
    Classroom,
    Course,
    Enrollment,
    Grade,
    GradeAudit,
    GradeSheet,
    ResultPublication,
    SchoolSettings,
    Subject,
    TeacherAssignment,
    TimetableEntry,
)


class HistoricalAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(HistoricalAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


for model in [Grade, GradeSheet, GradeAudit, ResultPublication, Attendance]:
    admin.site.register(model, ReadOnlyAdmin)
for model in [
    AcademicYear,
    Assessment,
    Classroom,
    Course,
    Enrollment,
    SchoolSettings,
    Subject,
    TeacherAssignment,
    TimetableEntry,
]:
    admin.site.register(model, HistoricalAdmin)
admin.site.site_header = "مدیریت مکتب"
admin.site.site_title = "مکتب"
