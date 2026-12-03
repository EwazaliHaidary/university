from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, OperationalError, close_old_connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from students.models import Student
from teacher.models import Teacher
from school.models import AcademicYear
from .models import TeacherSalaries, fee, paingFee
from .services import (
    adjust_fee,
    confirm_fee_period,
    reconcile_salary_period,
    void_payment,
)


class FinancialHistoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "fictional-recorder", password="Fictional-12345!"
        )
        self.viewer = get_user_model().objects.create_superuser(
            "fictional-viewer", "viewer@example.test", "Fictional-12345!"
        )
        self.student = Student.objects.create(
            name="Test", last_name="Student", father_name="Parent", fees=1000
        )
        self.charge = fee.objects.create(
            student=self.student, fees=1000, total_fee=1000, month="حمل", year=1405
        )
        self.teacher = Teacher.objects.create(
            name="Test",
            last_name="Teacher",
            subject="Math",
            address="A",
            current_address="B",
            email="teacher@example.test",
            phone="0700000000",
            salary=1000,
        )

    def grant(self, *names):
        self.user.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="Finance", codename__in=names
            )
        )

    def test_fee_receipt_does_not_change_after_installment(self):
        first = paingFee.objects.create(
            student_fee=self.charge, amount=400, created_by=self.user
        )
        paingFee.objects.create(
            student_fee=self.charge, amount=600, created_by=self.viewer
        )
        self.assertEqual(
            (first.snapshot_base, first.snapshot_total, first.snapshot_remaining),
            (1000, 400, 600),
        )
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("fee_receipt", args=[first.pk]))
        self.assertContains(response, "400.00")
        self.assertContains(response, "600.00")
        self.assertContains(response, self.user.username)
        self.assertNotContains(response, self.viewer.username)

    def test_salary_receipt_and_period_base_survive_salary_change(self):
        first = TeacherSalaries.objects.create(
            teacher=self.teacher,
            amount=Decimal("400"),
            month="حمل",
            year=1405,
            created_by=self.user,
        )
        self.teacher.salary = 2000
        self.teacher.save()
        TeacherSalaries.objects.create(
            teacher=self.teacher,
            amount=Decimal("600"),
            month="حمل",
            year=1405,
            created_by=self.viewer,
        )
        with self.assertRaises(ValidationError):
            TeacherSalaries.objects.create(
                teacher=self.teacher, amount=Decimal("1"), month="حمل", year=1405
            )
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("salary_receipt", args=[first.pk]))
        self.assertContains(response, "400.00")
        self.assertContains(response, "600.00")
        self.assertContains(response, self.user.username)
        self.assertNotContains(response, self.viewer.username)

    def test_salary_request_is_idempotent_and_records_actor(self):
        self.grant("add_teachersalaries", "view_teachersalaries")
        self.client.force_login(self.user)
        payload = {
            "teacher": self.teacher.pk,
            "month": "حمل",
            "year": 1405,
            "amount": 400,
            "submission_id": uuid.uuid4(),
        }
        first = self.client.post(reverse("teacher_salary_add"), payload)
        self.assertEqual(first.status_code, 302)
        repeated = self.client.post(reverse("teacher_salary_add"), payload)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(TeacherSalaries.objects.count(), 1)
        self.assertEqual(TeacherSalaries.objects.get().created_by, self.user)

    def test_invalid_salary_period_is_rejected(self):
        with self.assertRaises(ValidationError):
            TeacherSalaries.objects.create(
                teacher=self.teacher, amount=100, month="حمل", year=1
            )
        self.grant("add_teachersalaries")
        self.client.force_login(self.user)
        url = reverse("salary_balance")
        self.assertEqual(
            self.client.get(
                url,
                {
                    "kind": "teacher",
                    "payee": self.teacher.pk,
                    "year": "1",
                    "month": "حمل",
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                url,
                {
                    "kind": "teacher",
                    "payee": self.teacher.pk,
                    "year": "1405",
                    "month": "invalid",
                },
            ).status_code,
            400,
        )

    def test_duplicate_request_and_void_history(self):
        self.grant("add_paingfee", "view_fee", "view_paingfee", "change_paingfee")
        self.client.force_login(self.user)
        token = uuid.uuid4()
        payload = {
            "student": self.student.pk,
            "year": 1405,
            "month": "حمل",
            "amount": 400,
            "payment_date": "1405/01/01",
            "submission_id": token,
        }
        url = reverse("fee_add")
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        self.assertEqual(self.charge.payments.count(), 1)
        item = self.charge.payments.get()
        outsider = get_user_model().objects.create_user("outsider")
        with self.assertRaises(PermissionDenied):
            void_payment(actor=outsider, payment=item, reason="incorrect")
        self.assertEqual(
            self.client.post(
                reverse("payment_edit", args=[item.pk]), {"reason": "اشتباه در ثبت"}
            ).status_code,
            302,
        )
        item.refresh_from_db()
        self.assertEqual(item.voided_by, self.user)
        self.assertEqual(item.void_reason, "اشتباه در ثبت")
        self.assertIsNotNone(item.voided_at)
        self.assertEqual(self.charge.total_paid, 0)
        with self.assertRaises(ValidationError):
            item.amount = 1
            item.save()
        replacement = paingFee.objects.create(
            student_fee=self.charge, amount=600, created_by=self.user
        )
        self.assertEqual(replacement.snapshot_remaining, 400)
        self.assertEqual(self.charge.payments.count(), 2)

    def test_direct_financial_bulk_operations_are_rejected(self):
        with self.assertRaises(ValidationError):
            fee.objects.filter(pk=self.charge.pk).update(total_fee=1)
        with self.assertRaises(ValidationError):
            fee.objects.filter(pk=self.charge.pk).delete()
        with self.assertRaises(ValidationError):
            paingFee.objects.bulk_create([paingFee(student_fee=self.charge, amount=10)])

    def test_existing_charge_rejects_a_different_academic_year(self):
        self.grant("add_paingfee", "view_fee")
        self.client.force_login(self.user)
        year = AcademicYear.objects.create(
            name="fictional year",
            start_date=date(2026, 3, 21),
            end_date=date(2027, 3, 20),
        )
        response = self.client.post(
            reverse("fee_add"),
            {
                "student": self.student.pk,
                "year": 1405,
                "month": "حمل",
                "academic_year": year.pk,
                "amount": 400,
                "payment_date": "1405/01/01",
                "submission_id": uuid.uuid4(),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(self.charge.payments.exists())

    def test_legacy_unknown_and_period_review_are_explicit(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=100)
        paingFee._base_manager.filter(pk=payment.pk).update(
            snapshot_base=None,
            snapshot_total=None,
            snapshot_remaining=None,
            snapshot_status="",
        )
        fee._base_manager.filter(pk=self.charge.pk).update(period_needs_review=True)
        with self.assertRaises(ValidationError):
            paingFee.objects.create(student_fee=self.charge, amount=100)
        self.client.force_login(self.viewer)
        self.assertContains(
            self.client.get(reverse("fee_receipt", args=[payment.pk])), "نامشخص"
        )
        with self.assertRaises(PermissionDenied):
            confirm_fee_period(actor=self.user, charge=self.charge, reason="checked")
        confirm_fee_period(
            actor=self.viewer, charge=self.charge, reason="اسناد بررسی شد"
        )
        self.charge.refresh_from_db()
        self.assertEqual(self.charge.period_reviewed_by, self.viewer)
        self.assertEqual(self.charge.period_review_reason, "اسناد بررسی شد")
        paingFee.objects.create(student_fee=self.charge, amount=100)

    def test_review_preserves_inconsistent_legacy_fields(self):
        fee._base_manager.filter(pk=self.charge.pk).update(
            total_fee=1500, note="", period_needs_review=True
        )
        confirm_fee_period(actor=self.viewer, charge=self.charge, reason="بررسی اسناد")
        self.charge.refresh_from_db()
        self.assertEqual(
            (self.charge.fees, self.charge.total_fee, self.charge.note),
            (1000, 1500, ""),
        )
        self.assertFalse(self.charge.period_needs_review)

    def test_salary_void_excluded_from_report(self):
        salary = TeacherSalaries.objects.create(
            teacher=self.teacher, amount=400, month="حمل", year=1405
        )
        void_payment(actor=self.viewer, payment=salary, reason="اصلاح")
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("report"), {"year": 1405, "month": "حمل"})
        self.assertEqual(response.context["total_salary"], 0)

    def test_fee_adjustment_is_audited_and_does_not_change_receipt(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=400)
        with self.assertRaises(PermissionDenied):
            adjust_fee(
                actor=self.user, charge=self.charge, new_total=1200, reason="document"
            )
        with self.assertRaises(ValidationError):
            adjust_fee(
                actor=self.viewer, charge=self.charge, new_total=300, reason="document"
            )
        event = adjust_fee(
            actor=self.viewer, charge=self.charge, new_total=1200, reason="مدرک اصلاح"
        )
        self.assertEqual(
            (event.old_total, event.new_total, event.actor), (1000, 1200, self.viewer)
        )
        payment.refresh_from_db()
        self.charge.refresh_from_db()
        self.assertEqual(payment.snapshot_base, 1000)
        self.assertEqual(payment.snapshot_remaining, 600)
        self.assertEqual(self.charge.remaining, 800)

    def test_report_does_not_net_legacy_credit_against_another_month(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=1000)
        paingFee._base_manager.filter(pk=payment.pk).update(amount=3000)
        fee.objects.create(
            student=self.student, fees=1000, total_fee=1000, month="ثور", year=1405
        )
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("fee_report"), {"year": 1405})
        row = next(
            item
            for item in response.context["rows"]
            if item["student"].pk == self.student.pk
        )
        self.assertEqual(row["credit"], 2000)
        self.assertEqual(row["unpaid"], 11000)

    def test_legacy_salary_reconciliation_never_invents_old_snapshot(self):
        old = TeacherSalaries.objects.create(
            teacher=self.teacher, amount=400, month="ثور", year=1405
        )
        TeacherSalaries._base_manager.filter(pk=old.pk).update(
            snapshot_base=None,
            snapshot_total=None,
            snapshot_remaining=None,
            snapshot_status="",
        )
        old.refresh_from_db()
        with self.assertRaises(ValidationError):
            TeacherSalaries.objects.create(
                teacher=self.teacher, amount=100, month="ثور", year=1405
            )
        with self.assertRaises(PermissionDenied):
            reconcile_salary_period(
                actor=self.user, salary=old, base=Decimal("1000"), reason="ledger"
            )
        reconcile_salary_period(
            actor=self.viewer,
            salary=old,
            base=Decimal("1000"),
            reason="بررسی دفتر معاش",
        )
        new = TeacherSalaries.objects.create(
            teacher=self.teacher, amount=600, month="ثور", year=1405
        )
        self.assertEqual(new.snapshot_remaining, 0)
        old.refresh_from_db()
        self.assertIsNone(old.snapshot_base)


class ConcurrentPaymentTests(TransactionTestCase):
    def setUp(self):
        student = Student.objects.create(
            name="Concurrent", last_name="Student", father_name="Parent", fees=1000
        )
        self.charge = fee.objects.create(
            student=student, fees=1000, total_fee=1000, month="حمل", year=1405
        )
        self.teacher = Teacher.objects.create(
            name="Concurrent",
            last_name="Teacher",
            subject="Math",
            address="A",
            current_address="B",
            email="parallel@example.test",
            phone="0700000011",
            salary=1000,
        )

    def run_parallel(self, salary=False):
        gate = Barrier(2)

        def post(_):
            close_old_connections()
            try:
                gate.wait(timeout=5)
                if salary:
                    TeacherSalaries.objects.create(
                        teacher_id=self.teacher.pk,
                        amount=Decimal("700"),
                        month="حمل",
                        year=1405,
                    )
                else:
                    paingFee.objects.create(student_fee_id=self.charge.pk, amount=700)
                return "posted"
            except (ValidationError, OperationalError, IntegrityError):
                return "rejected"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(post, range(2)))
        self.assertEqual(results.count("posted"), 1, results)
        self.assertEqual(results.count("rejected"), 1, results)

    def test_fee_concurrent_overpayment(self):
        self.run_parallel()
        self.assertEqual(self.charge.total_paid, 700)

    def test_salary_concurrent_overpayment(self):
        self.run_parallel(salary=True)
        self.assertEqual(TeacherSalaries.objects.count(), 1)
