from django.contrib import admin
from .models import TeacherSalaries,fee,paingFee
# Register your models here.

admin.site.register(TeacherSalaries)
admin.site.register(fee)
admin.site.register(paingFee)
