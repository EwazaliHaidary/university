from django.contrib import admin

from .models import Teacher


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("name", "last_name", "user", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "last_name", "user__username")

    def get_readonly_fields(self, request, obj=None):
        return (
            () if request.user.has_perm("teacher.link_teacher_account") else ("user",)
        )

    def has_delete_permission(self, request, obj=None):
        return False
