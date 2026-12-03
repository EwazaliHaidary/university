import re

from django import forms
from django.core.exceptions import ValidationError

from school.jalali import use_jalali_fields

from .models import Student


def validate_phone(value):
    if value and not re.fullmatch(r"(?:07[0-9]{8}|\+93[0-9]{9})", value):
        raise ValidationError("شماره را به شکل 07xxxxxxxx یا +93xxxxxxxxx وارد کنید.")
    return value


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "name",
            "father_name",
            "last_name",
            "guardian_name",
            "guardian_phone",
            "phone",
            "email",
            "address",
            "DOB",
            "fees",
            "status",
        ]
        widgets = {"DOB": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        use_jalali_fields(self)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_phone(self):
        return validate_phone(self.cleaned_data.get("phone", ""))

    def clean_guardian_phone(self):
        return validate_phone(self.cleaned_data.get("guardian_phone", ""))

    def clean_email(self):
        email = self.cleaned_data.get("email") or None
        if (
            email
            and Student.objects.filter(email=email)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError("این ایمیل قبلاً ثبت شده است.")
        return email

    def clean(self):
        data = super().clean()
        names = {
            field: data.get(field) for field in ("name", "father_name", "last_name")
        }
        if (
            all(names.values())
            and Student.objects.filter(**names).exclude(pk=self.instance.pk).exists()
        ):
            raise ValidationError(
                "شاگردی با همین نام، نام پدر و تخلص قبلاً ثبت شده است."
            )
        return data
