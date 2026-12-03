from django.urls import path
from . import views

urlpatterns = [
    path("", views.teacher_list, name="teacher_list"),
    path("dashboard/", views.dashboard, name="Dashboard"),
    path("add_teacher/", views.addTeacher, name="add_teacher"),
    path("teacher_details/<int:id>", views.teacher_details, name="teacher_details"),
    path("update_teacher/<int:id>", views.teacher_update, name="update_teacher"),
    path("teacher_delete/<int:id>", views.teacher_delete, name="teacher_delete"),
]
