from django.urls import path
from . import views
urlpatterns = [
     path("report",views.SalaryReport, name="report"),
]
