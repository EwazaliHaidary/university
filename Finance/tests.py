from datetime import date
from decimal import Decimal
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from students.models import Student
from teacher.models import Teacher
from Employee.models import Employee
from school.models import AcademicYear

from .forms import SalaryForm, StudentFees, SalaryPaymentForm
from .models import MONTH_CHOICES, TeacherSalaries, fee, paingFee


class FinanceTests(TestCase):
    def setUp(self):
        self.academic_year = AcademicYear.objects.create(
            name="1405", start_date=date(2026, 3, 21), end_date=date(2027, 3, 20)
        )
        self.student = Student.objects.create(
            name="آزمون", father_name="پدر", last_name="اول", fees=1000
        )
        self.charge = fee.objects.create(
            student=self.student, fees=1000, total_fee=1000, month="حمل", year=1405
        )
        self.user = get_user_model().objects.create_user(
            username="finance", password="finance-test-password"
        )
        self.client.force_login(self.user)

    def grant(self, *names):
        self.user.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="Finance", codename__in=names
            )
        )

    def test_fee_states_distinguish_partial_from_paid(self):
        self.assertEqual(self.charge.status, "unpaid")
        paingFee.objects.create(
            student_fee=self.charge, amount=400, payment_date=date(2026, 5, 1)
        )
        self.assertEqual(self.charge.status, "partial")
        self.assertEqual(self.charge.remaining, 600)
        paingFee.objects.create(
            student_fee=self.charge, amount=600, payment_date=date(2026, 5, 2)
        )
        self.assertEqual(self.charge.status, "paid")
        self.assertEqual(self.charge.remaining, 0)

    def test_overpayment_and_zero_rejected(self):
        for amount in (0, -1, 1001):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                paingFee.objects.create(student_fee=self.charge, amount=amount)
        self.assertEqual(self.charge.payments.count(), 0)

    def test_existing_overpayment_remains_visible_as_credit(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=1000)
        paingFee._base_manager.filter(pk=payment.pk).update(
            amount=3000
        )  # simulate a legacy database
        charge = fee.objects.with_totals().get(pk=self.charge.pk)
        self.assertEqual(charge.status, "overpaid")
        self.assertEqual(charge.credit, 2000)
        self.assertEqual(charge.remaining, 0)

    def test_posted_payment_cannot_be_edited_or_deleted(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=200)
        payment.amount = 100
        with self.assertRaises(ValidationError):
            payment.save()
        with self.assertRaises(ValidationError):
            payment.delete()
        self.assertEqual(self.charge.total_paid, 200)

    def test_database_blocks_nonpositive_payment(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            paingFee._base_manager.bulk_create(
                [paingFee(student_fee=self.charge, amount=0)]
            )

    def test_fee_and_salary_data_are_not_exposed_to_ordinary_users(self):
        for name in ("fees", "teacher_salary_list", "report"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("payment_add", args=[self.charge.pk]),
                {"amount": 200, "payment_date": "2026-05-01"},
            ).status_code,
            403,
        )

    def test_payment_endpoint_records_actor_and_rejects_excess(self):
        self.grant("view_fee", "add_paingfee", "view_paingfee")
        url = reverse("payment_add", args=[self.charge.pk])
        response = self.client.post(
            url,
            {
                "amount": 400,
                "payment_date": "2026-05-01",
                "note": "رسید آزمون",
                "submission_id": uuid.uuid4(),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.charge.payments.get().created_by, self.user)
        response = self.client.post(
            url,
            {
                "amount": 700,
                "payment_date": "2026-05-01",
                "submission_id": uuid.uuid4(),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(self.charge.payments.count(), 1)

    def test_receipt_requires_payment_history_permission(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=200)
        self.grant("view_fee")
        self.assertEqual(
            self.client.get(reverse("fee_receipt", args=[payment.pk])).status_code, 403
        )
        self.grant("view_paingfee")
        self.assertEqual(
            self.client.get(reverse("fee_receipt", args=[payment.pk])).status_code, 200
        )

    def test_fee_list_uses_one_aggregate_for_totals(self):
        for month in ("ثور", "جوزا"):
            fee.objects.create(
                student=self.student, fees=1000, total_fee=1000, month=month, year=1405
            )
        with self.assertNumQueries(1):
            charges = list(fee.objects.with_totals())
            self.assertEqual(
                [charge.remaining for charge in charges], [1000, 1000, 1000]
            )

    def test_new_charge_preserves_base_fee_and_requires_note_for_extra_amount(self):
        data = {
            "student": self.student.pk,
            "total_fee": 2500,
            "month": "ثور",
            "year": 1405,
            "pay_date": "2026-05-01T10:30",
        }
        missing_note = StudentFees(data)
        self.assertFalse(missing_note.is_valid())
        self.assertIn("note", missing_note.errors)
        form = StudentFees({**data, "note": "هزینهٔ ترانسپورت"})
        self.assertTrue(form.is_valid(), form.errors)
        charge = form.save()
        self.assertEqual(charge.total_fee, 2500)
        self.assertEqual(charge.fees, 1000)

    def test_salary_accepts_exactly_one_teacher_or_employee(self):
        employee = Employee.objects.create(
            name="کارمند",
            last_name="اول",
            old_address="کابل",
            current_address="کابل",
            DOB=date(1990, 1, 1),
            phone="0700000001",
            salary=4500,
        )
        form = SalaryForm(
            {"employee": employee.pk, "amount": 4500, "month": "حمل", "year": 1405}
        )
        self.assertTrue(form.is_valid(), form.errors)
        salary = form.save()
        self.assertEqual(salary.employee, employee)
        self.assertIsNone(salary.teacher)

        invalid = SalaryForm(
            {
                "employee": employee.pk,
                "teacher": "",
                "amount": 4500,
                "month": "ثور",
                "year": 1405,
            }
        )
        invalid.data = invalid.data.copy()
        invalid.data["teacher"] = Teacher.objects.create(
            name="استاد",
            last_name="دوم",
            subject="دری",
            address="کابل",
            current_address="کابل",
            email="both@example.com",
            phone="0700000002",
            salary=1000,
        ).pk
        self.assertFalse(invalid.is_valid())

    def test_salary_report_filters_actual_queryset_by_month(self):
        teacher = Teacher.objects.create(
            name="استاد",
            last_name="اول",
            subject="ریاضی",
            address="کابل",
            current_address="کابل",
            email="salary@example.com",
            phone="0700000000",
            salary=3000,
        )
        TeacherSalaries.objects.create(
            teacher=teacher, amount=1200, month="حمل", year=1405
        )
        TeacherSalaries.objects.create(
            teacher=teacher, amount=2300, month="ثور", year=1405
        )
        self.grant("view_teachersalaries")
        response = self.client.get(reverse("report"), {"month": "ثور", "year": 1405})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_salary"], Decimal("2300"))
        self.assertEqual([row.month for row in response.context["salary"]], ["ثور"])

    def test_malformed_report_filter_is_validation_error(self):
        self.grant("view_teachersalaries")
        response = self.client.get(reverse("report"), {"year": "not-a-year"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_payment_redirects_to_printable_receipt(self):
        self.grant("view_fee", "add_paingfee", "view_paingfee")
        response = self.client.post(
            reverse("payment_add", args=[self.charge.pk]),
            {
                "amount": 400,
                "payment_date": "1405/02/11",
                "note": "نقد",
                "submission_id": uuid.uuid4(),
            },
        )
        payment = self.charge.payments.get()
        self.assertRedirects(response, reverse("fee_receipt", args=[payment.pk]))
        receipt = self.client.get(reverse("fee_receipt", args=[payment.pk]))
        self.assertContains(receipt, self.student.father_name)
        self.assertContains(receipt, self.student.admission_number)
        self.assertContains(receipt, "@page { size: A6", html=False, count=0)

    def test_fee_report_includes_active_students_without_charge(self):
        second = Student.objects.create(
            name="دوم", father_name="پدر", last_name="شاگرد", fees=500
        )
        paingFee.objects.create(student_fee=self.charge, amount=400)
        self.grant("view_fee")
        response = self.client.get(
            reverse("fee_report"), {"year": 1405, "month": "حمل"}
        )
        self.assertEqual(response.status_code, 200)
        rows = {row["student"].pk: row for row in response.context["rows"]}
        self.assertEqual(rows[self.student.pk]["unpaid"], 600)
        self.assertEqual(rows[second.pk]["expected"], 500)
        self.assertEqual(response.context["totals"]["unpaid"], 1100)

    def test_payment_only_flow_creates_one_month_charge_and_allows_repeated_payments(
        self,
    ):
        self.grant("add_paingfee", "view_fee", "view_paingfee")
        url = reverse("fee_add")
        month = MONTH_CHOICES[1][0]
        payload = {
            "student": self.student.pk,
            "month": month,
            "year": 1405,
            "academic_year": self.academic_year.pk,
            "amount": 300,
            "payment_date": "1405/02/11",
            "submission_id": uuid.uuid4(),
        }
        first = self.client.post(url, payload)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(
            fee.objects.filter(student=self.student, month=month, year=1405).count(), 1
        )
        balance = self.client.get(
            reverse("fee_balance"),
            {"student": self.student.pk, "month": month, "year": 1405},
        )
        self.assertEqual(balance.json()["total_paid"], 300)
        self.assertEqual(balance.json()["remaining"], 700)
        second = self.client.post(
            url, {**payload, "amount": 700, "submission_id": uuid.uuid4()}
        )
        self.assertEqual(second.status_code, 302)
        charge = fee.objects.get(student=self.student, month=month, year=1405)
        self.assertEqual(charge.total_paid, 1000)
        self.assertEqual(charge.remaining, 0)
        self.assertEqual(charge.status, "paid")
        overpay = self.client.post(
            url, {**payload, "amount": 1, "submission_id": uuid.uuid4()}
        )
        self.assertEqual(overpay.status_code, 200)
        self.assertTrue(overpay.context["form"].errors)

    def test_financial_year_is_independent_of_academic_year_label(self):
        self.grant("add_paingfee")
        self.academic_year.name = "دورهٔ آموزشی"
        self.academic_year.save()
        payload = {
            "student": self.student.pk,
            "month": "حوت",
            "year": 1405,
            "academic_year": self.academic_year.pk,
            "amount": 100,
            "payment_date": "1405/12/01",
            "submission_id": uuid.uuid4(),
        }
        self.assertEqual(self.client.post(reverse("fee_add"), payload).status_code, 302)
        self.assertEqual(
            self.client.post(
                reverse("fee_add"),
                {
                    **payload,
                    "month": "حمل",
                    "year": 1406,
                    "submission_id": uuid.uuid4(),
                },
            ).status_code,
            302,
        )
        self.assertTrue(
            fee.objects.filter(student=self.student, year=1406, month="حمل").exists()
        )

    def test_fee_creation_permission_does_not_authorize_payment(self):
        self.grant("add_fee")
        self.assertEqual(self.client.post(reverse("fee_add"), {}).status_code, 403)

    def test_partial_salary_payments_and_salary_receipt(self):
        teacher = Teacher.objects.create(
            name="Ø§Ø³ØªØ§Ø¯",
            last_name="Ø¢Ø²Ù…ÙˆÙ†",
            subject="Ø±ÛŒØ§Ø¶ÛŒ",
            address="Ú©Ø§Ø¨Ù„",
            current_address="Ú©Ø§Ø¨Ù„",
            email="partial-salary@example.com",
            phone="0700000099",
            salary=1000,
        )
        month = MONTH_CHOICES[0][0]
        first = SalaryPaymentForm(
            {
                "teacher": teacher.pk,
                "employee": "",
                "amount": 400,
                "month": month,
                "year": 1405,
                "submission_id": uuid.uuid4(),
            }
        )
        self.assertTrue(first.is_valid(), first.errors)
        payment = first.save()
        second = SalaryPaymentForm(
            {
                "teacher": teacher.pk,
                "employee": "",
                "amount": 600,
                "month": month,
                "year": 1405,
                "submission_id": uuid.uuid4(),
            }
        )
        self.assertTrue(second.is_valid(), second.errors)
        second.save()
        payment.refresh_from_db()
        self.assertEqual(payment.total_paid, 1000)
        self.assertEqual(payment.remaining, 0)
        self.grant("view_teachersalaries")
        self.grant("add_teachersalaries")
        balance = self.client.get(
            reverse("salary_balance"),
            {"kind": "teacher", "payee": teacher.pk, "month": month, "year": 1405},
        )
        self.assertEqual(balance.json()["paid"], "1000")
        self.assertEqual(Decimal(balance.json()["remaining"]), Decimal("0"))
        receipt = self.client.get(reverse("salary_receipt", args=[payment.pk]))
        self.assertEqual(receipt.status_code, 200)
        self.assertContains(receipt, "1000")
        self.assertContains(receipt, payment.snapshot_status)

    def test_payment_admin_cannot_change_or_delete_even_as_superuser(self):
        admin = get_user_model().objects.create_superuser(
            username="supervisor",
            password="test-supervisor-password",
            email="admin@example.com",
        )
        payment = paingFee.objects.create(student_fee=self.charge, amount=200)
        self.client.force_login(admin)
        change = reverse("admin:Finance_paingfee_change", args=[payment.pk])
        delete = reverse("admin:Finance_paingfee_delete", args=[payment.pk])
        self.assertEqual(self.client.post(change, {"amount": 100}).status_code, 403)
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 403)
        payment.refresh_from_db()
        self.assertEqual(payment.amount, 200)
