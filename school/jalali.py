"""Shared Jalali date form fields.

Dates remain Gregorian in Django and the database. These fields convert only at
the form boundary so existing models, queries, constraints and routes keep their
original behaviour.
"""

import re
from datetime import date, datetime

import jdatetime
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
DATE_PATTERN = re.compile(
    r"^(?P<year>\d{4})[/-](?P<month>\d{1,2})[/-](?P<day>\d{1,2})"
    r"(?:[ T](?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?)?$"
)


def normalize_digits(value):
    return str(value).translate(PERSIAN_DIGITS).strip()


def _local_datetime(value):
    if timezone.is_aware(value):
        return timezone.localtime(value)
    return value


def format_jalali_date(value):
    if not value:
        return ""
    if isinstance(value, datetime):
        value = _local_datetime(value).date()
    if isinstance(value, date):
        return jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d")
    return value


def format_jalali_datetime(value):
    if not value:
        return ""
    if isinstance(value, datetime):
        value = _local_datetime(value)
        jalali = jdatetime.date.fromgregorian(date=value.date()).strftime("%Y/%m/%d")
        return f"{jalali} {value.strftime('%H:%M')}"
    return value


class JalaliDateInput(forms.TextInput):
    input_type = "text"

    def __init__(self, attrs=None):
        defaults = {
            "class": "form-control jalali-input",
            "inputmode": "numeric",
            "autocomplete": "off",
            "placeholder": "نمونه: ۱۴۰۵/۰۹/۰۷",
            "data-jalali": "date",
            "data-jalali-today": jdatetime.date.today().strftime("%Y/%m/%d"),
        }
        defaults.update(attrs or {})
        super().__init__(defaults)

    def format_value(self, value):
        return format_jalali_date(value)


class JalaliDateTimeInput(forms.TextInput):
    input_type = "text"

    def __init__(self, attrs=None):
        defaults = {
            "class": "form-control jalali-input",
            "inputmode": "numeric",
            "autocomplete": "off",
            "placeholder": "نمونه: ۱۴۰۵/۰۹/۰۷ ۰۸:۳۰",
            "data-jalali": "datetime",
            "data-jalali-today": jdatetime.date.today().strftime("%Y/%m/%d"),
        }
        defaults.update(attrs or {})
        super().__init__(defaults)

    def format_value(self, value):
        return format_jalali_datetime(value)


class JalaliDateField(forms.DateField):
    widget = JalaliDateInput
    default_error_messages = {
        **forms.DateField.default_error_messages,
        "invalid": "تاریخ جلالی معتبر را به شکل ۱۴۰۵/۰۹/۰۷ وارد کنید.",
    }

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value

        normalized = normalize_digits(value)
        match = DATE_PATTERN.fullmatch(normalized)
        if match and match.group("hour") is None:
            parts = {key: int(match.group(key)) for key in ("year", "month", "day")}
            if 1200 <= parts["year"] <= 1600:
                try:
                    return jdatetime.date(
                        parts["year"], parts["month"], parts["day"]
                    ).togregorian()
                except ValueError as exc:
                    raise ValidationError(
                        self.error_messages["invalid"], code="invalid"
                    ) from exc

        return super().to_python(normalized.replace("/", "-"))


class JalaliDateTimeField(forms.DateTimeField):
    widget = JalaliDateTimeInput
    default_error_messages = {
        **forms.DateTimeField.default_error_messages,
        "invalid": "تاریخ و ساعت جلالی معتبر را به شکل ۱۴۰۵/۰۹/۰۷ ۰۸:۳۰ وارد کنید.",
    }

    def to_python(self, value):
        if value in self.empty_values or isinstance(value, datetime):
            return super().to_python(value)

        normalized = normalize_digits(value)
        match = DATE_PATTERN.fullmatch(normalized)
        if match:
            parts = {key: int(match.group(key)) for key in ("year", "month", "day")}
            if 1200 <= parts["year"] <= 1600:
                try:
                    gregorian = jdatetime.date(
                        parts["year"], parts["month"], parts["day"]
                    ).togregorian()
                except ValueError as exc:
                    raise ValidationError(
                        self.error_messages["invalid"], code="invalid"
                    ) from exc
                hour = int(match.group("hour") or 0)
                minute = int(match.group("minute") or 0)
                second = int(match.group("second") or 0)
                normalized = (
                    f"{gregorian.isoformat()} {hour:02d}:{minute:02d}:{second:02d}"
                )

        return super().to_python(normalized.replace("/", "-"))


def use_jalali_fields(form):
    """Replace generated Django date fields while preserving their validation."""

    for name, field in list(form.fields.items()):
        field_class = None
        if isinstance(field, forms.DateTimeField):
            field_class = JalaliDateTimeField
        elif isinstance(field, forms.DateField):
            field_class = JalaliDateField
        if not field_class or isinstance(field, (JalaliDateField, JalaliDateTimeField)):
            continue

        label = (field.label or "").replace("میلادی", "جلالی")
        help_text = (field.help_text or "").replace("میلادی", "جلالی")
        if not help_text:
            help_text = (
                "تاریخ و ساعت را با تقویم جلالی وارد کنید."
                if field_class is JalaliDateTimeField
                else "تاریخ را با تقویم جلالی وارد کنید."
            )

        error_messages = dict(field.error_messages)
        error_messages["invalid"] = field_class.default_error_messages["invalid"]
        replacement = field_class(
            required=field.required,
            label=label,
            initial=field.initial,
            help_text=help_text,
            validators=field.validators,
            localize=field.localize,
            disabled=field.disabled,
            label_suffix=field.label_suffix,
            error_messages=error_messages,
            show_hidden_initial=field.show_hidden_initial,
        )
        replacement.widget.attrs.update(field.widget.attrs)
        replacement.widget.attrs["class"] = "form-control jalali-input"
        replacement.widget.attrs["type"] = "text"
        form.fields[name] = replacement
