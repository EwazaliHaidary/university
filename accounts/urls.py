from django.urls import path
from . import views
from . import email_verification

urlpatterns = [
    path("account/email/", email_verification.request_email, name="email_request"),
    path(
        "account/email/verify/<str:token>/",
        email_verification.verify_email_link,
        name="email_verify",
    ),
    path(
        "account/email/confirm/", email_verification.confirm_email, name="email_confirm"
    ),
    path("create_user/", views.create_user, name="create_user"),
    path("user_list/", views.user_list, name="user_list"),
]
