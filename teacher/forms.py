from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from students.forms import validate_phone

from .models import Teacher


class TeacherForm(forms.ModelForm):
    class Meta:
        model = Teacher
        fields = ["name", "last_name", "subject", "address", "current_address", "email", "phone", "salary", "photo", "is_active", "user"]

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not actor or not actor.has_perm("teacher.link_teacher_account"):
            self.fields.pop("user")
        else:
            self.fields["user"].queryset = get_user_model().objects.filter(
                Q(teacher_profile__isnull=True) | Q(pk=self.instance.user_id), is_active=True
            ).order_by("username")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else "form-control"

    def clean_phone(self):
        return validate_phone(self.cleaned_data["phone"])

    def clean_salary(self):
        value = self.cleaned_data["salary"]
        if value < 0:
            raise forms.ValidationError("معاش نمی‌تواند منفی باشد.")
        return value
