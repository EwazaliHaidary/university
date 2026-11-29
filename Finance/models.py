from decimal import Decimal

import jdatetime
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce, Now
from django.utils import timezone


MONTH_CHOICES = [(name, name) for name in (
    'حمل', 'ثور', 'جوزا', 'سرطان', 'اسد', 'سنبله',
    'میزان', 'عقرب', 'قوس', 'جدی', 'دلو', 'حوت',
)]


def current_shamsi_year():
    return jdatetime.date.today().year


class TeacherSalaries(models.Model):
    teacher = models.ForeignKey(
        'teacher.Teacher', on_delete=models.PROTECT, null=True, blank=True,
        verbose_name='استاد',
    )
    employee = models.ForeignKey(
        'Employee.Employee', on_delete=models.PROTECT, null=True, blank=True,
        verbose_name='کارمند',
    )
    amount = models.DecimalField('مبلغ معاش', max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    month = models.CharField('ماه', max_length=20, choices=MONTH_CHOICES)
    year = models.PositiveIntegerField('سال هجری شمسی', default=current_shamsi_year)
    academic_year = models.ForeignKey('school.AcademicYear', on_delete=models.PROTECT, null=True, blank=True, verbose_name='سال تعلیمی')
    pay_date = models.DateField('تاریخ پرداخت', auto_now_add=True)

    class Meta:
        ordering = ['-year', '-pay_date', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['teacher', 'month', 'year'],
                condition=models.Q(teacher__isnull=False),
                name='unique_teacher_salary',
            ),
            models.UniqueConstraint(
                fields=['employee', 'month', 'year'],
                condition=models.Q(employee__isnull=False),
                name='unique_employee_salary',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(teacher__isnull=False, employee__isnull=True)
                    | models.Q(teacher__isnull=True, employee__isnull=False)
                ),
                name='salary_exactly_one_payee',
            ),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='salary_amount_positive'),
        ]
        verbose_name = 'معاش'
        verbose_name_plural = 'معاشات استادان و کارمندان'

    @property
    def payee(self):
        return self.teacher or self.employee

    @property
    def payee_type(self):
        return 'استاد' if self.teacher_id else 'کارمند'

    def __str__(self):
        return f'{self.payee} — {self.year} / {self.month}'

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('سوابق معاش حذف نمی‌شود؛ برای اصلاح، ویرایش کنید.')


class FeeQuerySet(models.QuerySet):
    def with_totals(self):
        return self.annotate(paid_total=Coalesce(Sum('payments__amount'), Value(0)))


class fee(models.Model):
    student = models.ForeignKey('students.Student', on_delete=models.PROTECT, verbose_name='شاگرد')
    fees = models.PositiveIntegerField('مبلغ قدیمی فیس')
    month = models.CharField('ماه', max_length=20, choices=MONTH_CHOICES, default='حمل')
    year = models.PositiveIntegerField('سال هجری شمسی', default=current_shamsi_year)
    academic_year = models.ForeignKey('school.AcademicYear', on_delete=models.PROTECT, null=True, blank=True, verbose_name='سال تعلیمی')
    pay_date = models.DateTimeField('تاریخ سررسید', default=timezone.now)
    total_fee = models.PositiveIntegerField('فیس قابل پرداخت', validators=[MinValueValidator(1)])
    note = models.CharField('توضیحات مبلغ اضافی', max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = FeeQuerySet.as_manager()

    class Meta:
        ordering = ['-year', '-pk']
        unique_together = ('student', 'month', 'year')
        constraints = [models.CheckConstraint(condition=models.Q(total_fee__gt=0), name='fee_total_positive')]
        verbose_name = 'فیس شاگرد'
        verbose_name_plural = 'فیس شاگردان'

    def __str__(self):
        return f'{self.student} — {self.year} / {self.month}'

    @property
    def total_paid(self):
        if hasattr(self, 'paid_total'):
            return self.paid_total
        return self.payments.aggregate(total=Sum('amount'))['total'] or 0

    @property
    def remaining(self):
        return max(self.total_fee - self.total_paid, 0)

    @property
    def credit(self):
        return max(self.total_paid - self.total_fee, 0)

    @property
    def status(self):
        paid = self.total_paid
        if paid == 0:
            return 'unpaid'
        if paid < self.total_fee:
            return 'partial'
        return 'overpaid' if paid > self.total_fee else 'paid'

    @property
    def status_label(self):
        return {'unpaid': 'پرداخت نشده', 'partial': 'قسمی', 'paid': 'تکمیل', 'overpaid': 'پرداخت اضافی قدیمی؛ نیاز به بررسی'}[self.status]

    def clean(self):
        super().clean()
        if self.total_fee and self.fees is not None and self.total_fee > self.fees and not self.note.strip():
            raise ValidationError({'note': 'برای مبلغ بیشتر از فیس اصلی، نوشتن توضیحات الزامی است.'})
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            if original.payments.exists():
                fields = ('student_id', 'total_fee', 'fees', 'note', 'month', 'year', 'academic_year_id')
                if any(getattr(original, field) != getattr(self, field) for field in fields):
                    raise ValidationError('فیس دارای پرداخت قابل تغییر نیست؛ سوابق مالی باید حفظ شود.')

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('سوابق فیس حذف نمی‌شود.')


class paingFee(models.Model):
    student_fee = models.ForeignKey(fee, on_delete=models.PROTECT, related_name='payments', verbose_name='فیس')
    amount = models.PositiveIntegerField('مبلغ پرداخت', validators=[MinValueValidator(1)])
    payment_date = models.DateField('تاریخ پرداخت (میلادی)', default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, editable=False)
    note = models.CharField('یادداشت / شماره رسید', max_length=250, blank=True)

    class Meta:
        ordering = ['-payment_date', '-pk']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='payment_amount_positive')]
        verbose_name = 'پرداخت فیس'
        verbose_name_plural = 'پرداخت‌های فیس'

    def __str__(self):
        return str(self.amount)

    def clean(self):
        super().clean()
        if not self._state.adding:
            raise ValidationError('رسید ثبت‌شده قابل ویرایش نیست.')
        if self.student_fee_id and self.amount is not None:
            charge = fee.objects.with_totals().get(pk=self.student_fee_id)
            if self.amount > charge.remaining:
                raise ValidationError({'amount': 'مبلغ بیشتر از باقی‌ماندهٔ فیس است.'})

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('رسید ثبت‌شده قابل ویرایش نیست.')
        with transaction.atomic():
            # Serialize payments on SQLite and PostgreSQL.
            fee.objects.filter(pk=self.student_fee_id).update(updated_at=Now())
            fee.objects.select_for_update().get(pk=self.student_fee_id)
            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('رسید ثبت‌شده قابل حذف نیست.')
