from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    FeeAdjustment,
    SalaryPeriodReconciliation,
    TeacherSalaries,
    fee,
    paingFee,
)


def void_payment(*, actor, payment, reason):
    """Record a one-way void; corrections are a void followed by a new payment."""
    permission = (
        "Finance.change_teachersalaries"
        if isinstance(payment, TeacherSalaries)
        else "Finance.change_paingfee"
    )
    if not actor.is_authenticated or not actor.has_perm(permission):
        raise PermissionDenied
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("دلیل ابطال الزامی است.")
    with transaction.atomic():
        # Lock the actual persisted balance owner, not mutable caller state.
        payment = type(payment).objects.get(pk=payment.pk)
        if isinstance(payment, TeacherSalaries):
            model = payment._meta.get_field(
                "teacher" if payment.teacher_id else "employee"
            ).remote_field.model
            model.objects.select_for_update().get(
                pk=payment.teacher_id or payment.employee_id
            )
        else:
            fee.objects.select_for_update().get(pk=payment.student_fee_id)
        payment = type(payment).objects.select_for_update().get(pk=payment.pk)
        if payment.voided_at:
            raise ValidationError("این پرداخت قبلاً باطل شده است.")
        payment.voided_at = timezone.now()
        payment.voided_by = actor
        payment.void_reason = reason
        payment._authorized_void = True
        try:
            payment.save(update_fields=["voided_at", "voided_by", "void_reason"])
        finally:
            del payment._authorized_void
        return payment


def confirm_fee_period(*, actor, charge, reason):
    if not actor.is_authenticated or not actor.has_perm("Finance.change_fee"):
        raise PermissionDenied
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("دلیل تأیید الزامی است.")
    with transaction.atomic():
        charge = fee.objects.select_for_update().get(pk=charge.pk)
        if not charge.period_needs_review:
            raise ValidationError("این دوره قبلاً بررسی شده است.")
        # Do not revalidate or rewrite unrelated historical fields while
        # recording the review; legacy data may violate today's rules.
        fee.objects.filter(pk=charge.pk)._mark_review(actor=actor, reason=reason)
        charge.refresh_from_db()
        return charge


def reconcile_salary_period(*, actor, salary, base, reason):
    if not actor.is_authenticated or not actor.has_perm(
        "Finance.change_teachersalaries"
    ):
        raise PermissionDenied
    reason = (reason or "").strip()
    if not reason or base is None or base <= 0:
        raise ValidationError("مبلغ مبنا و دلیل تطبیق الزامی است.")
    from django.db.models import Sum

    with transaction.atomic():
        salary = TeacherSalaries.objects.get(pk=salary.pk)
        model = salary._meta.get_field(
            "teacher" if salary.teacher_id else "employee"
        ).remote_field.model
        model.objects.select_for_update().get(
            pk=salary.teacher_id or salary.employee_id
        )
        entries = TeacherSalaries.objects.filter(
            teacher_id=salary.teacher_id,
            employee_id=salary.employee_id,
            month=salary.month,
            year=salary.year,
        )
        first = entries.order_by("pk").first()
        if not first or first.snapshot_base is not None:
            raise ValidationError("این دوره نیازی به تعیین مبلغ مبنای قدیمی ندارد.")
        paid = (
            entries.filter(voided_at__isnull=True).aggregate(total=Sum("amount"))[
                "total"
            ]
            or 0
        )
        if paid > base:
            raise ValidationError(
                "پرداخت‌های قدیمی از مبلغ مبنا بیشتر است؛ ابتدا اعتبار را جداگانه بررسی کنید."
            )
        item = SalaryPeriodReconciliation(
            teacher_id=salary.teacher_id,
            employee_id=salary.employee_id,
            month=salary.month,
            year=salary.year,
            base=base,
            reason=reason,
            actor=actor,
        )
        item._authorized_reconciliation = True
        item.save()
        return item


def adjust_fee(*, actor, charge, new_total, reason):
    if not actor.is_authenticated or not actor.has_perm("Finance.change_fee"):
        raise PermissionDenied
    reason = (reason or "").strip()
    if not reason or not isinstance(new_total, int) or new_total <= 0:
        raise ValidationError("مبلغ صحیح و دلیل اصلاح الزامی است.")
    with transaction.atomic():
        charge = fee.objects.select_for_update().get(pk=charge.pk)
        if charge.period_needs_review:
            raise ValidationError("ابتدا دورهٔ قدیمی را بررسی کنید.")
        if new_total == charge.total_fee:
            raise ValidationError("مبلغ تازه با مبلغ قبلی یکسان است.")
        if new_total < charge.total_paid:
            raise ValidationError("مبلغ فیس نمی‌تواند از پرداخت‌های معتبر کمتر باشد.")
        item = FeeAdjustment(
            charge=charge,
            old_total=charge.total_fee,
            new_total=new_total,
            actor=actor,
            reason=reason,
        )
        item._authorized_adjustment = True
        item.save()
        charge.total_fee = new_total
        charge._authorized_adjustment = True
        charge.save(update_fields=["total_fee", "updated_at"])
        return item
