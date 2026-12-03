from django.urls import path
from . import views

urlpatterns = [
    path("report", views.SalaryReport, name="report"),
    path("fee-report/", views.FeeReport, name="fee_report"),
]
