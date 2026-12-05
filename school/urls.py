from django.urls import path
from . import report_views, views

app_name = "school"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("setup/", views.setup_index, name="setup_index"),
    path('setup/grading/', views.annual_policy, name='annual_policy'),
    path('setup/grading/<int:pk>/', views.annual_policy, name='annual_policy_edit'),
    path('setup/grading/<int:pk>/subject/', views.annual_subject_rule, name='annual_subject_rule'),
    path("setup/<str:kind>/", views.setup, name="setup"),
    path("setup/<str:kind>/<int:pk>/", views.setup, name="setup_edit"),
    path("grades/", views.grade_courses, name="grade_courses"),
    path('grades/annual/<int:course_id>/', views.annual_grade_entry, name='annual_grade_entry'),
    path('annual/review/', views.annual_review, name='annual_review'),
    path('annual/reports/', report_views.annual_bulk_reports, name='annual_bulk_reports'),
    path('annual/reports/pdf/', report_views.annual_bulk_report_pdf, name='annual_bulk_report_pdf'),
    path('annual/reports/<int:pk>/', report_views.annual_report_card, name='annual_report_card'),
    path('annual/reports/<int:pk>/pdf/', report_views.annual_report_pdf, name='annual_report_pdf'),
    path(
        "grades/<int:course_id>/<int:assessment_id>/",
        views.grade_entry,
        name="grade_entry",
    ),
    path("review/", views.review_results, name="review"),
    path("attendance/", views.attendance, name="attendance"),
    path("timetable/", views.timetable, name="timetable"),
    path("promotion/", views.promotion, name="promotion"),
    path("audit/", views.audit, name="audit"),
    path("reports/", report_views.bulk_reports, name="bulk_reports"),
    path("reports/pdf/", report_views.bulk_report_pdf, name="bulk_report_pdf"),
    path("reports/<int:pk>/", report_views.report_card, name="report_card"),
    path("reports/<int:pk>/pdf/", report_views.report_pdf, name="report_pdf"),
    path(
        "reports/history/<int:pk>/", report_views.report_history, name="report_history"
    ),
]
