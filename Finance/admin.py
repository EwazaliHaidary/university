from django.contrib import admin

from .models import TeacherSalaries, fee, paingFee


@admin.register(TeacherSalaries)
class SalaryAdmin(admin.ModelAdmin):
    list_display = ["teacher", "amount", "month", "year", "academic_year"]
    list_filter = ["year", "month", "academic_year"]

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(fee)
class FeeAdmin(admin.ModelAdmin):
    list_display = ["student", "total_fee", "month", "year"]
    readonly_fields = [
        "student",
        "fees",
        "total_fee",
        "month",
        "year",
        "academic_year",
        "pay_date",
        "created_at",
        "updated_at",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(paingFee)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["student_fee", "amount", "payment_date", "created_by"]
    readonly_fields = [
        "student_fee",
        "amount",
        "payment_date",
        "created_at",
        "created_by",
        "note",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
