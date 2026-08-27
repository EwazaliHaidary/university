from django.urls import path
from . import views
urlpatterns = [
    path('teacher_salary_list/', views.Salari_list , name='teacher_salary_list'),
    path('teacher_salary_add/',views.Salary_add,name="teacher_salary_add"),
    path('teacher_salary_update/<int:id>',views.Edit_salary, name = "teacher_salary_update"),
    path("teacher_salary_delete/<int:pk>",views.Delete_salary, name="teacher_salary_delete"),
    path("fees/", views.ListStudentFee, name="fees"),
]