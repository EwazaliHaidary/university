from decimal import Decimal
import uuid

import jdatetime
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce, Now
from django.utils import timezone

MONTH_CHOICES = [
    (name, name)
    for name in (
        "حمل",
        "ثور",
        "جوزا",
        "سرطان",
        "اسد",
        "سنبله",
        "میزان",
        "عقرب",
        "قوس",
        "جدی",
        "دلو",
        "حوت",
    )
]


def current_shamsi_year():
    return jdatetime.date.today().year


class PostedQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("تغییر مستقیم پرداخت ثبت‌شده مجاز نیست.")

    def delete(self):
        raise ValidationError("حذف پرداخت ثبت‌شده مجاز نیست.")

    def bulk_create(self, *args, **kwargs):
        raise ValidationError("ثبت دسته‌ای پرداخت مجاز نیست.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("تغییر دسته‌ای پرداخت مجاز نیست.")


class PostedPayment(models.Model):
    """Immutable receipt values; null snapshots mark unknown historical data."""

    submission_id = models.UUIDField(unique=True, null=True, blank=True, editable=False)
    snapshot_base = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False
    )
    snapshot_total = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False
    )
    snapshot_remaining = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False
    )
    snapshot_status = models.CharField(max_length=30, blank=True, editable=False)
    voided_at = models.DateTimeField(null=True, blank=True, editable=False)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        editable=False,
        related_name="+",
    )
    void_reason = models.TextField(blank=True, editable=False)
    objects = PostedQuerySet.as_manager()

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        raise ValidationError("پرداخت ثبت‌شده حذف نمی‌شود؛ آن را با دلیل باطل کنید.")


class SalaryPeriodReconciliation(models.Model):
    teacher = models.ForeignKey(
        "teacher.Teacher", null=True, blank=True, on_delete=models.PROTECT
    )
    employee = models.ForeignKey(
        "Employee.Employee", null=True, blank=True, on_delete=models.PROTECT
    )
    month = models.CharField(max_length=20, choices=MONTH_CHOICES)
    year = models.PositiveIntegerField()
    base = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    reason = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = PostedQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(teacher__isnull=False, employee__isnull=True)
                    | models.Q(teacher__isnull=True, employee__isnull=False)
                ),
                name="reconcile_salary_one_payee",
            ),
            models.UniqueConstraint(
                fields=["teacher", "month", "year"],
                condition=models.Q(teacher__isnull=False),
                name="reconcile_salary_teacher_period",
            ),
            models.UniqueConstraint(
                fields=["employee", "month", "year"],
                condition=models.Q(employee__isnull=False),
                name="reconcile_salary_employee_period",
            ),
            models.CheckConstraint(
                condition=models.Q(base__gt=0), name="reconcile_salary_positive_base"
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk or not getattr(self, "_authorized_reconciliation", False):
            raise ValidationError(
                "تطبیق حساب تنها از مسیر مجاز ثبت می‌شود و قابل تغییر نیست."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("سابقهٔ تطبیق حذف نمی‌شود.")


def salary_period_base(prior, payee):
    first = prior.order_by("pk").first()
    if not first:
        return Decimal(payee.salary or 0)
    if first.snapshot_base is not None:
        return first.snapshot_base
    reconciliation = SalaryPeriodReconciliation.objects.filter(
        teacher_id=first.teacher_id,
        employee_id=first.employee_id,
        month=first.month,
        year=first.year,
    ).first()
    if not reconciliation:
        raise ValidationError(
            "معاش این دوره سابقهٔ قدیمی نامشخص دارد؛ ابتدا تطبیق حساب لازم است."
        )
    return reconciliation.base


class TeacherSalaries(PostedPayment):
    teacher = models.ForeignKey(
        "teacher.Teacher",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="استاد",
    )
    employee = models.ForeignKey(
        "Employee.Employee",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="کارمند",
    )
    amount = models.DecimalField(
        "مبلغ معاش",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    month = models.CharField("ماه", max_length=20, choices=MONTH_CHOICES)
    year = models.PositiveIntegerField("سال هجری شمسی", default=current_shamsi_year)
    academic_year = models.ForeignKey(
        "school.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="سال تعلیمی",
    )
    pay_date = models.DateField("تاریخ پرداخت", auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="recorded_salaries",
    )

    class Meta:
        ordering = ["-year", "-pay_date", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(teacher__isnull=False, employee__isnull=True)
                    | models.Q(teacher__isnull=True, employee__isnull=False)
                ),
                name="salary_exactly_one_payee",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="salary_amount_positive"
            ),
        ]
        verbose_name = "معاش"
        verbose_name_plural = "معاشات استادان و کارمندان"

    @property
    def payee(self):
        return self.teacher or self.employee

    @property
    def payee_type(self):
        return "استاد" if self.teacher_id else "کارمند"

    @property
    def original_salary(self):
        return (
            self.snapshot_base
            if self.snapshot_base is not None
            else (getattr(self.payee, "salary", 0) or 0)
        )

    @property
    def total_paid(self):
        return (
            type(self)
            .objects.filter(
                teacher_id=self.teacher_id,
                employee_id=self.employee_id,
                month=self.month,
                year=self.year,
                voided_at__isnull=True,
            )
            .aggregate(total=Sum("amount"))["total"]
            or 0
        )

    @property
    def remaining(self):
        return max(self.original_salary - self.total_paid, 0)

    @property
    def status_label(self):
        return (
            "پرداخت‌نشده"
            if self.total_paid == 0
            else ("قسمی" if self.remaining else "تکمیل")
        )

    def __str__(self):
        return f"{self.payee} — {self.year} / {self.month}"

    def clean(self):
        super().clean()
        if self.year is not None and not 1200 <= self.year <= 2000:
            raise ValidationError({"year": "سال مالی هجری شمسی معتبر نیست."})

    def save(self, *args, **kwargs):
        if self.pk:
            if not getattr(self, "_authorized_void", False):
                raise ValidationError(
                    "پرداخت ثبت‌شده قابل ویرایش نیست؛ آن را با دلیل باطل کنید."
                )
            return super().save(*args, **kwargs)
        with transaction.atomic():
            self.full_clean()
            model = self._meta.get_field(
                "teacher" if self.teacher_id else "employee"
            ).remote_field.model
            payee = model.objects.select_for_update().get(
                pk=self.teacher_id or self.employee_id
            )
            if not payee.is_active:
                raise ValidationError("دریافت‌کنندهٔ معاش فعال نیست.")
            prior = type(self).objects.filter(
                teacher_id=self.teacher_id,
                employee_id=self.employee_id,
                month=self.month,
                year=self.year,
            )
            base = salary_period_base(prior, payee)
            paid = prior.filter(voided_at__isnull=True).aggregate(total=Sum("amount"))[
                "total"
            ] or Decimal("0")
            if paid > base or self.amount > base - paid:
                raise ValidationError(
                    "مبلغ بیشتر از باقی‌ماندهٔ معاش است یا حساب به بررسی نیاز دارد."
                )
            self.snapshot_base = base
            self.snapshot_total = paid + self.amount
            self.snapshot_remaining = base - self.snapshot_total
            self.snapshot_status = "تکمیل" if self.snapshot_remaining == 0 else "قسمی"
            self.submission_id = self.submission_id or uuid.uuid4()
            return super().save(*args, **kwargs)


class FeeQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("تغییر مستقیم فیس مجاز نیست؛ از مسیر اصلاح استفاده کنید.")

    def delete(self):
        raise ValidationError("فیس تاریخی حذف نمی‌شود.")

    def _locked_touch(self):
        return super().update(updated_at=Now())

    def _mark_review(self, *, actor, reason):
        return super().update(
            period_needs_review=False,
            period_review_reason=reason,
            period_reviewed_at=timezone.now(),
            period_reviewed_by=actor,
        )

    def with_totals(self):
        return self.annotate(
            paid_total=Coalesce(
                Sum(
                    "payments__amount",
                    filter=models.Q(payments__voided_at__isnull=True),
                ),
                Value(0),
            )
        )


class fee(models.Model):
    student = models.ForeignKey(
        "students.Student", on_delete=models.PROTECT, verbose_name="شاگرد"
    )
    fees = models.PositiveIntegerField("مبلغ قدیمی فیس")
    month = models.CharField("ماه", max_length=20, choices=MONTH_CHOICES, default="حمل")
    year = models.PositiveIntegerField("سال هجری شمسی", default=current_shamsi_year)
    academic_year = models.ForeignKey(
        "school.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="سال تعلیمی",
    )
    pay_date = models.DateTimeField("تاریخ سررسید", default=timezone.now)
    total_fee = models.PositiveIntegerField(
        "فیس قابل پرداخت", validators=[MinValueValidator(1)]
    )
    note = models.CharField("توضیحات مبلغ اضافی", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    period_needs_review = models.BooleanField(default=False, editable=False)
    period_review_reason = models.TextField(blank=True, editable=False)
    period_reviewed_at = models.DateTimeField(null=True, blank=True, editable=False)
    period_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        editable=False,
    )
    objects = FeeQuerySet.as_manager()

    class Meta:
        ordering = ["-year", "-pk"]
        unique_together = ("student", "month", "year")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total_fee__gt=0), name="fee_total_positive"
            )
        ]
        verbose_name = "فیس شاگرد"
        verbose_name_plural = "فیس شاگردان"

    def __str__(self):
        return f"{self.student} — {self.year} / {self.month}"

    @property
    def total_paid(self):
        if hasattr(self, "paid_total"):
            return self.paid_total
        return (
            self.payments.filter(voided_at__isnull=True).aggregate(total=Sum("amount"))[
                "total"
            ]
            or 0
        )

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
            return "unpaid"
        if paid < self.total_fee:
            return "partial"
        return "overpaid" if paid > self.total_fee else "paid"

    @property
    def status_label(self):
        return {
            "unpaid": "پرداخت نشده",
            "partial": "قسمی",
            "paid": "تکمیل",
            "overpaid": "پرداخت اضافی قدیمی؛ نیاز به بررسی",
        }[self.status]

    def clean(self):
        super().clean()
        if (
            self.total_fee
            and self.fees is not None
            and self.total_fee > self.fees
            and not self.note.strip()
            and not getattr(self, "_authorized_adjustment", False)
        ):
            raise ValidationError(
                {"note": "برای مبلغ بیشتر از فیس اصلی، نوشتن توضیحات الزامی است."}
            )
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            fields = (
                "student_id",
                "total_fee",
                "fees",
                "note",
                "month",
                "year",
                "academic_year_id",
            )
            if getattr(self, "_authorized_adjustment", False):
                fields = tuple(field for field in fields if field != "total_fee")
            if any(
                getattr(original, field) != getattr(self, field) for field in fields
            ):
                raise ValidationError(
                    "فیس ثبت‌شده قابل تغییر نیست؛ سوابق مالی باید حفظ شود."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("فیس تاریخی حذف نمی‌شود.")


class FeeAdjustment(models.Model):
    charge = models.ForeignKey(
        fee, on_delete=models.PROTECT, related_name="adjustments"
    )
    old_total = models.PositiveIntegerField()
    new_total = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    objects = PostedQuerySet.as_manager()

    def save(self, *args, **kwargs):
        if self.pk or not getattr(self, "_authorized_adjustment", False):
            raise ValidationError("اصلاح فیس فقط از مسیر مجاز ثبت می‌شود.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("سابقهٔ اصلاح فیس حذف نمی‌شود.")


class paingFee(PostedPayment):
    student_fee = models.ForeignKey(
        fee, on_delete=models.PROTECT, related_name="payments", verbose_name="فیس"
    )
    amount = models.PositiveIntegerField(
        "مبلغ پرداخت", validators=[MinValueValidator(1)]
    )
    payment_date = models.DateField("تاریخ پرداخت (میلادی)", default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
    )
    note = models.CharField("یادداشت / شماره رسید", max_length=250, blank=True)

    class Meta:
        ordering = ["-payment_date", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_amount_positive"
            )
        ]
        verbose_name = "پرداخت فیس"
        verbose_name_plural = "پرداخت‌های فیس"

    def __str__(self):
        return str(self.amount)

    def clean(self):
        super().clean()
        if self.student_fee_id and self.amount is not None:
            charge = fee.objects.with_totals().get(pk=self.student_fee_id)
            remaining = charge.remaining
            if self.amount > remaining:
                raise ValidationError({"amount": "مبلغ بیشتر از باقی‌ماندهٔ فیس است."})

    def save(self, *args, **kwargs):
        if self.pk:
            if not getattr(self, "_authorized_void", False):
                raise ValidationError(
                    "پرداخت ثبت‌شده قابل ویرایش نیست؛ آن را با دلیل باطل کنید."
                )
            return super().save(*args, **kwargs)
        with transaction.atomic():
            # Serialize payments on SQLite and PostgreSQL.
            fee.objects.filter(pk=self.student_fee_id)._locked_touch()
            charge = fee.objects.select_for_update().get(pk=self.student_fee_id)
            if charge.period_needs_review:
                raise ValidationError(
                    "دورهٔ فیس قدیمی ابتدا باید توسط مسئول بررسی شود."
                )
            self.full_clean()
            paid = charge.total_paid
            if paid > charge.total_fee:
                raise ValidationError("اعتبار قدیمی نیاز به تطبیق حساب دارد.")
            self.snapshot_base = charge.total_fee
            self.snapshot_total = paid + self.amount
            self.snapshot_remaining = charge.total_fee - self.snapshot_total
            self.snapshot_status = "تکمیل" if not self.snapshot_remaining else "قسمی"
            self.submission_id = self.submission_id or uuid.uuid4()
            return super().save(*args, **kwargs)
