import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from teacher.models import Teacher


class ProtectedMediaTests(TestCase):
    def test_teacher_photo_requires_permission_and_is_not_public_media(self):
        with tempfile.TemporaryDirectory() as directory, override_settings(
            MEDIA_ROOT=directory, DEBUG=True
        ):
            teacher = Teacher.objects.create(
                name="Fictional",
                last_name="Teacher",
                subject="Math",
                address="A",
                current_address="B",
                email="photo@example.test",
                phone="0700000044",
                salary=1000,
            )
            teacher.photo.save("fictional.png", ContentFile(b"test-image"))
            url = reverse("protected_teacher_photo", args=[teacher.pk])
            self.assertEqual(self.client.get(url).status_code, 302)
            user = get_user_model().objects.create_user("fictional-photo-user")
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)
            user.user_permissions.add(
                Permission.objects.get(
                    content_type__app_label="teacher", codename="view_teacher"
                )
            )
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"test-image")
            response.close()
            self.assertEqual(self.client.get(teacher.photo.url).status_code, 404)
