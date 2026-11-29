from django.urls import path
from . import views
urlpatterns = [
    path('teacher_salary_list/', views.Salari_list , name='teacher_salary_list'),
    path('teacher_salary_add/',views.Salary_add,name="teacher_salary_add"),
    path('teacher_salary_update/<int:id>',views.Edit_salary, name = "teacher_salary_update"),
    path("teacher_salary_delete/<int:pk>",views.Delete_salary, name="teacher_salary_delete"),
    path("fees/", views.ListStudentFee, name="fees"),
    path('fees/add/', views.fee_add, name='fee_add'),
    path('fees/<int:pk>/', views.fee_detail, name='fee_detail'),
    path('fees/<int:pk>/pay/', views.payment_add, name='payment_add'),
    path('fees/payments/<int:pk>/receipt/', views.fee_receipt, name='fee_receipt'),
]
