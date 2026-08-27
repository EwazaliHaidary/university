from django.contrib import admin
from .models import Employee
# Register your models here.
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ('name', 'last_name', 'phone', 'email', 'created_at')
    search_fields = ('name', 'last_name', 'phone', 'email')
    list_filter = ('created_at',)
admin.site.register(Employee, EmployeeAdmin)