import jdatetime
from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def shamsi(value):
    if not value:
        return "—"
    if hasattr(value, "hour"):
        value = (
            timezone.localtime(value).date()
            if timezone.is_aware(value)
            else value.date()
        )
    try:
        return jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d")
    except (TypeError, ValueError):
        return value


@register.filter
def shamsi_datetime(value):
    if not value:
        return "—"
    if not hasattr(value, "hour"):
        return shamsi(value)
    local_value = timezone.localtime(value) if timezone.is_aware(value) else value
    jalali_date = jdatetime.date.fromgregorian(date=local_value.date()).strftime(
        "%Y/%m/%d"
    )
    return f"{jalali_date}، ساعت {local_value.strftime('%H:%M')}"


@register.simple_tag
def shamsi_today():
    return jdatetime.date.today().strftime("%Y/%m/%d")
