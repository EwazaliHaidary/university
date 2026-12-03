import uuid
from unicodedata import normalize

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .models import PendingEmail, VerifiedEmail
from .password_reset import trusted_email_origin


def canonical_email(value):
    return normalize("NFKC", value).casefold()


def password_fingerprint(user):
    return salted_hmac(
        "accounts.email-verification.password", user.password
    ).hexdigest()


class EmailRequestForm(forms.Form):
    email = forms.EmailField(label="ایمیل تازه یا موجود")
    password = forms.CharField(label="رمز عبور فعلی", widget=forms.PasswordInput)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("رمز عبور درست نیست.")
        return password

    def clean_email(self):
        email = self.cleaned_data["email"]
        if len(canonical_email(email)) > 254:
            raise forms.ValidationError("ایمیل معتبر نیست.")
        return email


@login_required
@never_cache
@sensitive_post_parameters("password")
def request_email(request):
    form = EmailRequestForm(request.POST or None, user=request.user)
    sent = False
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        claimed = any(
            canonical_email(item) == canonical_email(email)
            for item in get_user_model()
            .objects.exclude(pk=request.user.pk)
            .exclude(email="")
            .values_list("email", flat=True)
            .iterator()
        )
        claimed |= any(
            canonical_email(item) == canonical_email(email)
            for item in VerifiedEmail.objects.exclude(user=request.user)
            .values_list("email", flat=True)
            .iterator()
        )
        if claimed:
            PendingEmail.objects.filter(user=request.user).delete()
            return render(
                request, "email_verification.html", {"form": form, "sent": True}
            )
        origin = trusted_email_origin()
        pending, _ = PendingEmail.objects.update_or_create(
            user=request.user, defaults={"email": email, "nonce": uuid.uuid4()}
        )
        token = signing.dumps(
            {
                "user": request.user.pk,
                "nonce": str(pending.nonce),
                "password": password_fingerprint(request.user),
            },
            salt="accounts.verify-email",
            compress=True,
        )
        link = f"{origin.scheme}://{origin.netloc}" + reverse(
            "email_verify", kwargs={"token": token}
        )
        send_mail(
            "تأیید ایمیل سیستم مدیریت مکتب",
            f"برای تأیید ایمیل خود وارد حساب شوید و این پیوند را باز کنید:\n{link}",
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
        sent = True
    return render(request, "email_verification.html", {"form": form, "sent": sent})


def read_token(token, user):
    try:
        data = signing.loads(
            token, salt="accounts.verify-email", max_age=settings.PASSWORD_RESET_TIMEOUT
        )
        if data.get("user") != user.pk or not constant_time_compare(
            data.get("password", ""), password_fingerprint(user)
        ):
            return None
        return data
    except (signing.BadSignature, TypeError, AttributeError):
        return None


@login_required
@never_cache
def verify_email_link(request, token):
    if not read_token(token, request.user):
        return render(request, "email_verification_confirm.html", {"invalid": True})
    request.session["email_verification_token"] = token
    return redirect("email_confirm")


@login_required
@never_cache
def confirm_email(request):
    token = request.session.get("email_verification_token", "")
    data = read_token(token, request.user)
    pending = (
        PendingEmail.objects.filter(user=request.user, nonce=data["nonce"]).first()
        if data
        else None
    )
    if not pending:
        return render(request, "email_verification_confirm.html", {"invalid": True})
    if request.method == "POST":
        try:
            with transaction.atomic():
                pending = (
                    PendingEmail.objects.select_for_update()
                    .filter(pk=pending.pk, nonce=data["nonce"])
                    .first()
                )
                if not pending:
                    return render(
                        request, "email_verification_confirm.html", {"invalid": True}
                    )
                duplicate = any(
                    canonical_email(email) == canonical_email(pending.email)
                    for email in get_user_model()
                    .objects.exclude(pk=request.user.pk)
                    .exclude(email="")
                    .values_list("email", flat=True)
                    .iterator()
                )
                if duplicate:
                    return render(
                        request, "email_verification_confirm.html", {"duplicate": True}
                    )
                user = (
                    get_user_model().objects.select_for_update().get(pk=request.user.pk)
                )
                user.email = pending.email
                user.save(update_fields=["email"])
                VerifiedEmail.objects.update_or_create(
                    user=user, defaults={"email": pending.email}
                )
                pending.delete()
                request.session.pop("email_verification_token", None)
        except IntegrityError:
            return render(
                request, "email_verification_confirm.html", {"duplicate": True}
            )
        return render(request, "email_verification_confirm.html", {"complete": True})
    return render(request, "email_verification_confirm.html", {"email": pending.email})
