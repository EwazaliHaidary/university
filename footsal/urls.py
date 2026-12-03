"""
URL configuration for footsal project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from accounts.password_reset import SchoolPasswordResetView
from school import media_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("school/", include("school.urls")),
    path("", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "protected-media/teacher/<int:pk>/",
        media_views.teacher_photo,
        name="protected_teacher_photo",
    ),
    path(
        "protected-media/employee/<int:pk>/",
        media_views.employee_photo,
        name="protected_employee_photo",
    ),
    path(
        "protected-media/school-logo/",
        media_views.school_logo,
        name="protected_school_logo",
    ),
    path("password-reset/", SchoolPasswordResetView.as_view(), name="password_reset"),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path("teacher/", include("teacher.urls")),
    path("", include("students.urls")),
    path("employee/", include("Employee.urls")),
    path("", include("Finance.urls")),
    path("", include("accounts.urls")),
    path("", include("Reports.urls")),
]

handler404 = "school.views.not_found"
