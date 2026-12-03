from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .admin import TeacherAdmin
from .forms import TeacherForm
from .models import Teacher


class TeacherAccountTests(TestCase):
    def setUp(self):
        self.editor = get_user_model().objects.create_user("editor")
        self.editor.user_permissions.add(
            Permission.objects.get(codename="change_teacher")
        )
        self.owner = get_user_model().objects.create_user("teacher-owner")
        self.other = get_user_model().objects.create_user("other-account")
        self.teacher = Teacher.objects.create(
            name="Teacher",
            last_name="One",
            subject="Math",
            address="Kabul",
            current_address="Kabul",
            email="one@example.test",
            phone="0700000001",
            salary=5000,
            user=self.owner,
        )

    def test_crafted_post_cannot_relink_teacher_without_permission(self):
        data = {
            "name": "Teacher",
            "last_name": "One",
            "subject": "Math",
            "address": "Kabul",
            "current_address": "Kabul",
            "email": "one@example.test",
            "phone": "0700000001",
            "salary": 5000,
            "is_active": "on",
            "user": self.other.pk,
        }
        self.client.force_login(self.editor)
        response = self.client.post(
            reverse("update_teacher", args=[self.teacher.pk]), data
        )
        self.assertEqual(response.status_code, 302)
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.user_id, self.owner.pk)

    def test_account_link_permission_exposes_only_eligible_accounts(self):
        self.editor.user_permissions.add(
            Permission.objects.get(codename="link_teacher_account")
        )
        teachers_group, _ = Group.objects.get_or_create(name="Teachers")
        self.other.groups.add(teachers_group)
        self.editor = get_user_model().objects.get(pk=self.editor.pk)
        form = TeacherForm(actor=self.editor)
        self.assertIn(self.other, form.fields["user"].queryset)
        self.assertNotIn(self.owner, form.fields["user"].queryset)

    def test_admin_requires_link_permission_and_never_deletes(self):
        request = RequestFactory().get("/")
        request.user = self.editor
        model_admin = TeacherAdmin(Teacher, AdminSite())
        self.assertIn("user", model_admin.get_readonly_fields(request, self.teacher))
        self.assertFalse(model_admin.has_delete_permission(request, self.teacher))

    def test_deactivation_keeps_teacher_and_account(self):
        self.client.force_login(self.editor)
        self.assertEqual(
            self.client.post(
                reverse("teacher_delete", args=[self.teacher.pk])
            ).status_code,
            302,
        )
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_active)
        self.assertEqual(self.teacher.user_id, self.owner.pk)
