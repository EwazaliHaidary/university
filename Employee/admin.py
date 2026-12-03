from django.contrib import admin
from .models import Employee


class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("name", "last_name", "phone", "email", "created_at", "is_active")
    search_fields = ("name", "last_name", "phone", "email")
    list_filter = ("created_at", "is_active")

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Employee, EmployeeAdmin)
