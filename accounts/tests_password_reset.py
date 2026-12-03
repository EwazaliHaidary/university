from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import AuthRateBucket, VerifiedEmail


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_RESET_ORIGIN="https://school.example",
    AUTH_THROTTLE_ACCOUNT_LIMIT=3,
)
class PasswordRecoveryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "fictional", email="fictional@example.com", password="Old-password-456!"
        )

    def request_reset(self, email):
        return self.client.post(reverse("password_reset"), {"email": email})

    def test_generic_responses_only_verified_unique_addresses_receive_mail(self):
        a = self.request_reset("missing@example.com")
        b = self.request_reset(self.user.email)
        self.assertEqual(a.status_code, b.status_code)
        self.assertEqual(a.url, b.url)
        self.assertEqual(len(mail.outbox), 0)
        VerifiedEmail.objects.create(user=self.user, email=self.user.email)
        self.request_reset(self.user.email)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://school.example/reset/", mail.outbox[0].body)
        get_user_model().objects.create_user(
            "other", email=self.user.email.upper(), password="fictional-other-pass"
        )
        self.request_reset(self.user.email.upper())
        self.assertEqual(len(mail.outbox), 1)

    def test_changed_email_and_unusable_password_do_not_receive_mail(self):
        VerifiedEmail.objects.create(user=self.user, email="old@example.com")
        self.request_reset(self.user.email)
        self.user.set_unusable_password()
        self.user.save()
        VerifiedEmail.objects.filter(user=self.user).update(email=self.user.email)
        self.request_reset(self.user.email)
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_token_is_one_use_and_permissions_are_preserved(self):
        permission = Permission.objects.get(
            content_type__app_label="Finance", codename="view_fee"
        )
        self.user.user_permissions.add(permission)
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        link = reverse("password_reset_confirm", kwargs={"uidb64": uid, "token": token})
        first = self.client.get(link)
        self.assertEqual(first.status_code, 302)
        response = self.client.post(
            first.url,
            {
                "new_password1": "New-fictional-Password-927!",
                "new_password2": "New-fictional-Password-927!",
            },
        )
        self.assertRedirects(response, reverse("password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-fictional-Password-927!"))
        self.assertTrue(self.user.has_perm("Finance.view_fee"))
        self.assertFalse(default_token_generator.check_token(self.user, token))
        self.assertContains(self.client.get(link), "این پیوند معتبر نیست")

    @override_settings(PASSWORD_RESET_TIMEOUT=1)
    def test_token_expiry(self):
        from datetime import datetime

        token = default_token_generator.make_token(self.user)
        with patch.object(
            default_token_generator,
            "_now",
            return_value=datetime.now() + timedelta(seconds=3),
        ):
            self.assertFalse(default_token_generator.check_token(self.user, token))

    def test_login_admin_and_reset_throttle_expire(self):
        for url, data in (
            (reverse("login"), {"username": "fictional", "password": "wrong"}),
            (reverse("admin:login"), {"username": "fictional", "password": "wrong"}),
            (reverse("password_reset"), {"email": "fictional@example.com"}),
        ):
            AuthRateBucket.objects.all().delete()
            for _ in range(3):
                self.assertNotEqual(self.client.post(url, data).status_code, 429)
            self.assertEqual(self.client.post(url, data).status_code, 429)
            AuthRateBucket.objects.update(
                expires_at=timezone.now() - timedelta(seconds=1)
            )
            self.assertNotEqual(self.client.post(url, data).status_code, 429)

    def test_successful_login_clears_account_counter(self):
        url = reverse("login")
        self.client.post(url, {"username": "fictional", "password": "wrong"})
        response = self.client.post(
            url, {"username": "fictional", "password": "Old-password-456!"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AuthRateBucket.objects.count(), 1)  # client bucket remains

    def test_email_verification_changes_only_after_one_use_confirmation(self):
        self.client.force_login(self.user)
        url = reverse("email_request")
        response = self.client.post(
            url, {"email": "new@example.test", "password": "wrong"}
        )
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(response, "رمز عبور درست نیست")
        self.client.post(
            url, {"email": "new@example.test", "password": "Old-password-456!"}
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "fictional@example.com")
        link = next(
            line
            for line in mail.outbox[-1].body.splitlines()
            if line.startswith("https://")
        )
        first = self.client.get(urlsplit(link).path)
        self.assertRedirects(first, reverse("email_confirm"))
        self.client.post(reverse("email_confirm"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.test")
        self.assertEqual(self.user.verified_email.email, "new@example.test")
        self.assertContains(
            self.client.get(urlsplit(link).path, follow=True), "نامعتبر"
        )

    def test_email_confirmation_refuses_duplicate_and_wrong_account(self):
        other = get_user_model().objects.create_user(
            "other", email="else@example.test", password="Other-password-456!"
        )
        self.client.force_login(self.user)
        self.client.post(
            reverse("email_request"),
            {"email": "SHARED@example.test", "password": "Old-password-456!"},
        )
        link = next(
            line
            for line in mail.outbox[-1].body.splitlines()
            if line.startswith("https://")
        )
        other.email = "shared@example.test"
        other.save(update_fields=["email"])
        self.client.force_login(other)
        self.assertContains(self.client.get(urlsplit(link).path), "نامعتبر")
        self.client.force_login(self.user)
        self.client.get(urlsplit(link).path)
        self.assertContains(self.client.post(reverse("email_confirm")), "حساب دیگری")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "fictional@example.com")

    def test_email_request_does_not_mail_an_address_claimed_by_another_account(self):
        get_user_model().objects.create_user("other", email="shared@example.test")
        self.client.force_login(self.user)
        self.client.post(
            reverse("email_request"),
            {"email": "SHARED@example.test", "password": "Old-password-456!"},
        )
        self.assertEqual(len(mail.outbox), 0)
