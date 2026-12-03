from django.urls import path
from . import views

urlpatterns = [
    path("employee_list", views.employee_list, name="employee_list"),
    path("employee_add", views.Employee_add, name="employee_add"),
    path("employee_details/<int:id>", views.Employee_details, name="employee_details"),
    path("employee_update/<int:id>", views.Employee_update, name="employee_update"),
    path("employee_delete/<int:id>", views.Employee_delete, name="employee_delete"),
]
