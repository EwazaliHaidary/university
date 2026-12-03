from django import forms
from school.jalali import use_jalali_fields

from .models import Employee


class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = "__all__"
        labels = {
            "name": "نام",
            "last_name": "تخلص",
            "old_address": "آدرس اصلی",
            "current_address": "آدرس فعلی",
            "DOB": "تاریخ تولد (میلادی)",
            "phone": "شماره تماس",
            "email": "ایمیل اختیاری",
            "photo": "عکس",
            "is_active": "فعال",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "old_address": forms.TextInput(attrs={"class": "form-control"}),
            "current_address": forms.TextInput(attrs={"class": "form-control"}),
            "DOB": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"
            ),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "photo": forms.FileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        use_jalali_fields(self)

    def clean_phone(self):
        phone = self.cleaned_data["phone"]

        if len(phone) != 10 or not phone.isdigit():
            raise forms.ValidationError("پیام: لطفا شماره ۱۰ رقمی وارد کنید")

        if not phone.startswith("07"):
            raise forms.ValidationError("  پیام:‌ شماره شما باید با ۰۷ شروع شود ")

        return phone

    def clean_email(self):
        return self.cleaned_data.get("email") or None
