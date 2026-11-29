import jdatetime
from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def shamsi(value):
    if not value:
        return '—'
    if hasattr(value, 'hour'):
        value = timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    return jdatetime.date.fromgregorian(date=value).strftime('%Y/%m/%d')
