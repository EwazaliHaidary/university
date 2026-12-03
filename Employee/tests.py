from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import Employee


class EmployeeAccessTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            name="Worker",
            last_name="One",
            old_address="Kabul",
            current_address="Kabul",
            DOB=date(1990, 1, 1),
            phone="0700000002",
        )

    def test_details_require_login_and_view_permission(self):
        url = reverse("employee_details", args=[self.employee.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        user = get_user_model().objects.create_user("reader")
        self.client.force_login(user)
        self.assertEqual(self.client.get(url).status_code, 403)
        user.user_permissions.add(Permission.objects.get(codename="view_employee"))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_real_lowercase_permission_allows_deactivation(self):
        user = get_user_model().objects.create_user("editor")
        user.user_permissions.add(Permission.objects.get(codename="change_employee"))
        self.client.force_login(user)
        self.assertEqual(
            self.client.post(
                reverse("employee_delete", args=[self.employee.pk])
            ).status_code,
            302,
        )
        self.employee.refresh_from_db()
        self.assertFalse(self.employee.is_active)
