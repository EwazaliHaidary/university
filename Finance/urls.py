from django.urls import path
from . import views

urlpatterns = [
    path("teacher_salary_list/", views.Salari_list, name="teacher_salary_list"),
    path("teacher_salary_add/", views.Salary_add, name="teacher_salary_add"),
    path(
        "teacher_salary/<int:pk>/receipt/", views.salary_receipt, name="salary_receipt"
    ),
    path(
        "teacher_salary/<int:pk>/reconcile/",
        views.salary_reconcile,
        name="salary_reconcile",
    ),
    path("teacher_salary/balance/", views.salary_balance, name="salary_balance"),
    path(
        "teacher_salary_update/<int:id>",
        views.Edit_salary,
        name="teacher_salary_update",
    ),
    path(
        "teacher_salary_delete/<int:pk>",
        views.Delete_salary,
        name="teacher_salary_delete",
    ),
    path("fees/", views.ListStudentFee, name="fees"),
    path("fees/add/", views.fee_add, name="fee_add"),
    path("fees/balance/", views.fee_balance, name="fee_balance"),
    path("fees/<int:pk>/", views.fee_detail, name="fee_detail"),
    path(
        "fees/<int:pk>/confirm-period/",
        views.fee_confirm_period,
        name="fee_confirm_period",
    ),
    path("fees/<int:pk>/edit/", views.fee_edit, name="fee_edit"),
    path("fees/<int:pk>/delete/", views.fee_delete, name="fee_delete"),
    path("fees/<int:pk>/pay/", views.payment_add, name="payment_add"),
    path("fees/payments/<int:pk>/edit/", views.payment_edit, name="payment_edit"),
    path("fees/payments/<int:pk>/delete/", views.payment_delete, name="payment_delete"),
    path("fees/payments/<int:pk>/receipt/", views.fee_receipt, name="fee_receipt"),
]
