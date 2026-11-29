from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.urls import reverse


class AccountAccessTests(TestCase):
    def setUp(self):
        self.creator = get_user_model().objects.create_user("creator")
        self.creator.user_permissions.add(Permission.objects.get(codename="add_user"))
        self.privileged_group = Group.objects.create(name="Privileged")
        self.privileged_group.permissions.add(Permission.objects.get(codename="change_user"))
        self.client.force_login(self.creator)

    def test_crafted_role_assignment_does_not_escalate_privileges(self):
        response = self.client.post(reverse("create_user"), {"username": "new-user", "password1": "6uK!9qYr#2026", "password2": "6uK!9qYr#2026", "group": self.privileged_group.pk, "is_superuser": "on", "is_staff": "on"})
        self.assertEqual(response.status_code, 302)
        user = get_user_model().objects.get(username="new-user")
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.groups.exists())
        self.assertTrue(user.check_password("6uK!9qYr#2026"))

    def test_weak_password_is_rejected(self):
        response = self.client.post(reverse("create_user"), {"username": "weak-user", "password1": "123", "password2": "123"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="weak-user").exists())

    def test_missing_permission_blocks_user_listing(self):
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 403)
