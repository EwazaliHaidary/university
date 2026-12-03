from django.urls import path
from . import views

urlpatterns = [
    path("faculty_list/", views.Faculty_list, name="faculty_list"),
    path("faculty_add/", views.Faculty_add, name="faculty_add"),
    path("faculty_update/<int:id>", views.faculty_update, name="faculty_update"),
    path("faculty_delete/<int:id>", views.Faculty_delete, name="faculty_delete"),
]
