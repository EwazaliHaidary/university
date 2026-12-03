from urllib.parse import urlsplit
from unicodedata import normalize

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.views import PasswordResetView
from django.core.exceptions import ImproperlyConfigured


def trusted_email_origin():
    origin = urlsplit(settings.PASSWORD_RESET_ORIGIN)
    if (
        origin.scheme not in ("https", "http")
        or not origin.netloc
        or origin.username
        or origin.password
        or origin.path not in ("", "/")
        or origin.query
        or origin.fragment
        or (not settings.DEBUG and origin.scheme != "https")
    ):
        raise ImproperlyConfigured(
            "Configure PASSWORD_RESET_ORIGIN as a trusted HTTPS origin."
        )
    return origin


class VerifiedPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        canonical = lambda value: normalize("NFKC", value).casefold()
        # SQLite's case-insensitive lookup is ASCII-only; compare normalized
        # values across all addresses rather than overlooking a duplicate.
        users = [
            user
            for user in get_user_model()._default_manager.exclude(email="").iterator()
            if canonical(user.email) == canonical(email)
        ]
        # Never guess when multiple accounts claim the same address, even if
        # only one is currently active or has a verification record.
        if len(users) != 1:
            return
        user = users[0]
        verified = getattr(user, "verified_email", None)
        if (
            user.is_active
            and user.has_usable_password()
            and verified
            and canonical(verified.email) == canonical(user.email)
        ):
            yield user


class SchoolPasswordResetView(PasswordResetView):
    form_class = VerifiedPasswordResetForm
    email_template_name = "registration/password_reset_email.txt"
    subject_template_name = "registration/password_reset_subject.txt"

    def form_valid(self, form):
        origin = trusted_email_origin()
        form.save(
            use_https=origin.scheme == "https",
            domain_override=origin.netloc,
            email_template_name=self.email_template_name,
            subject_template_name=self.subject_template_name,
            request=self.request,
            from_email=self.from_email,
        )
        from django.http import HttpResponseRedirect

        return HttpResponseRedirect(self.get_success_url())
