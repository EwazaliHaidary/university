from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from students.models import Student
from teacher.models import Teacher

from .forms import StudentFees
from .models import TeacherSalaries, fee, paingFee


class FinanceTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(name='آزمون', father_name='پدر', last_name='اول', fees=1000)
        self.charge = fee.objects.create(student=self.student, fees=1000, total_fee=1000, month='حمل', year=1405)
        self.user = get_user_model().objects.create_user(username='finance', password='finance-test-password')
        self.client.force_login(self.user)

    def grant(self, *names):
        self.user.user_permissions.add(*Permission.objects.filter(content_type__app_label='Finance', codename__in=names))

    def test_fee_states_distinguish_partial_from_paid(self):
        self.assertEqual(self.charge.status, 'unpaid')
        paingFee.objects.create(student_fee=self.charge, amount=400, payment_date=date(2026, 5, 1))
        self.assertEqual(self.charge.status, 'partial')
        self.assertEqual(self.charge.remaining, 600)
        paingFee.objects.create(student_fee=self.charge, amount=600, payment_date=date(2026, 5, 2))
        self.assertEqual(self.charge.status, 'paid')
        self.assertEqual(self.charge.remaining, 0)

    def test_overpayment_and_zero_rejected(self):
        for amount in (0, -1, 1001):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                paingFee.objects.create(student_fee=self.charge, amount=amount)
        self.assertEqual(self.charge.payments.count(), 0)

    def test_existing_overpayment_remains_visible_as_credit(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=1000)
        paingFee.objects.filter(pk=payment.pk).update(amount=3000)
        charge = fee.objects.with_totals().get(pk=self.charge.pk)
        self.assertEqual(charge.status, 'overpaid')
        self.assertEqual(charge.credit, 2000)
        self.assertEqual(charge.remaining, 0)

    def test_receipt_and_paid_charge_are_immutable(self):
        payment = paingFee.objects.create(student_fee=self.charge, amount=200)
        payment.amount = 100
        with self.assertRaises(ValidationError):
            payment.save()
        with self.assertRaises(ValidationError):
            payment.delete()
        self.charge.total_fee = 1500
        with self.assertRaises(ValidationError):
            self.charge.save()

    def test_database_blocks_nonpositive_payment(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            paingFee.objects.bulk_create([paingFee(student_fee=self.charge, amount=0)])

    def test_fee_and_salary_data_are_not_exposed_to_ordinary_users(self):
        for name in ('fees', 'teacher_salary_list', 'report'):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.assertEqual(self.client.post(reverse('payment_add', args=[self.charge.pk]), {'amount': 200, 'payment_date': '2026-05-01'}).status_code, 403)

    def test_payment_endpoint_records_actor_and_rejects_excess(self):
        self.grant('view_fee', 'add_paingfee', 'view_paingfee')
        url = reverse('payment_add', args=[self.charge.pk])
        response = self.client.post(url, {'amount': 400, 'payment_date': '2026-05-01', 'note': 'رسید آزمون'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.charge.payments.get().created_by, self.user)
        response = self.client.post(url, {'amount': 700, 'payment_date': '2026-05-01'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertEqual(self.charge.payments.count(), 1)

    def test_fee_list_uses_one_aggregate_for_totals(self):
        for month in ('ثور', 'جوزا'):
            fee.objects.create(student=self.student, fees=1000, total_fee=1000, month=month, year=1405)
        with self.assertNumQueries(1):
            charges = list(fee.objects.with_totals())
            self.assertEqual([charge.remaining for charge in charges], [1000, 1000, 1000])

    def test_new_charge_form_sets_legacy_amount_without_losing_total(self):
        form = StudentFees({'student': self.student.pk, 'total_fee': 2500, 'month': 'ثور', 'year': 1405, 'pay_date': '2026-05-01T10:30'})
        self.assertTrue(form.is_valid(), form.errors)
        charge = form.save()
        self.assertEqual(charge.total_fee, 2500)
        self.assertEqual(charge.fees, 2500)

    def test_salary_report_filters_actual_queryset_by_month(self):
        teacher = Teacher.objects.create(name='استاد', last_name='اول', subject='ریاضی', address='کابل', current_address='کابل', email='salary@example.com', phone='0700000000', salary=1000)
        TeacherSalaries.objects.create(teacher=teacher, amount=1200, month='حمل', year=1405)
        TeacherSalaries.objects.create(teacher=teacher, amount=2300, month='ثور', year=1405)
        self.grant('view_teachersalaries')
        response = self.client.get(reverse('report'), {'month': 'ثور', 'year': 1405})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_salary'], Decimal('2300'))
        self.assertEqual([row.month for row in response.context['salary']], ['ثور'])

    def test_malformed_report_filter_is_validation_error(self):
        self.grant('view_teachersalaries')
        response = self.client.get(reverse('report'), {'year': 'not-a-year'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)

    def test_payment_admin_cannot_change_or_delete_even_as_superuser(self):
        admin = get_user_model().objects.create_superuser(username='supervisor', password='test-supervisor-password', email='admin@example.com')
        payment = paingFee.objects.create(student_fee=self.charge, amount=200)
        self.client.force_login(admin)
        change = reverse('admin:Finance_paingfee_change', args=[payment.pk])
        delete = reverse('admin:Finance_paingfee_delete', args=[payment.pk])
        self.assertEqual(self.client.post(change, {'amount': 100}).status_code, 403)
        self.assertEqual(self.client.post(delete, {'post': 'yes'}).status_code, 403)
        payment.refresh_from_db()
        self.assertEqual(payment.amount, 200)
