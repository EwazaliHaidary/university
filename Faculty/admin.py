from django.contrib import admin
from .models import Faculty, Departments
# Register your models here.

class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name','code','head_department')
admin.site.register(Departments,DepartmentAdmin)

class FacultyAdmin(admin.ModelAdmin):
    list_display = ('name','code','Dean')
admin.site.register(Faculty,FacultyAdmin)