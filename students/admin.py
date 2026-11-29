from django.contrib import admin

from .models import Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("admission_number", "name", "father_name", "last_name", "status")
    search_fields = ("admission_number", "name", "father_name", "guardian_phone")
    list_filter = ("status",)
    readonly_fields = ("admission_number", "enrollment_date")

    def has_delete_permission(self, request, obj=None):
        return False
