from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .forms import StudentForm
from .models import Student


class StudentRecordTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "registrar", password="not-a-default-password"
        )
        self.user.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="students",
                codename__in=["view_student", "change_student"],
            )
        )
        self.client.force_login(self.user)
        self.student = Student.objects.create(
            name="Ahmad", father_name="Karim", last_name="Saifi", fees=100
        )

    def test_search_filters_before_pagination_and_keeps_query(self):
        for index in range(23):
            Student.objects.create(
                name=f"Search {index}",
                father_name="Parent",
                last_name=str(index),
                fees=0,
            )
        response = self.client.get(
            reverse("student_list"), {"search": "Search", "page": 2}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["seek_page"].paginator.count, 23)
        self.assertEqual(len(response.context["seek_page"]), 3)
        self.assertEqual(response.context["search"], "Search")
        self.assertNotContains(response, self.student.admission_number)
        self.assertContains(response, "search=Search")

    def test_student_email_optional_and_admission_number_stable(self):
        first = self.student.admission_number
        self.student.name = "Edited"
        self.student.save()
        self.student.refresh_from_db()
        self.assertEqual(self.student.admission_number, first)
        form = StudentForm(
            {
                "name": "Zahra",
                "father_name": "Ali",
                "last_name": "Ahmadi",
                "fees": 0,
                "status": "active",
                "email": "",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        second = form.save()
        self.assertIsNone(second.email)
        self.assertNotEqual(second.admission_number, first)

    def test_duplicate_uses_father_name_and_allows_own_update(self):
        data = {
            "name": "Ahmad",
            "father_name": "Karim",
            "last_name": "Saifi",
            "fees": 100,
            "status": "active",
        }
        self.assertFalse(StudentForm(data).is_valid())
        own = StudentForm(data, instance=self.student)
        self.assertTrue(own.is_valid(), own.errors)
        data["father_name"] = "Different"
        self.assertTrue(StudentForm(data).is_valid())

    def test_deactivation_retains_student(self):
        response = self.client.post(reverse("student_delete", args=[self.student.pk]))
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.status, "inactive")

    def test_personal_records_require_permission(self):
        outsider = get_user_model().objects.create_user("outsider")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse("student_list")).status_code, 403)
