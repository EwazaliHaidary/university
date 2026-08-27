from django import forms
from .models import Student
from django.core.exceptions import ValidationError
import re

class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = "__all__"
        widgets = {
            "name": forms.TextInput(attrs={"class":"form-control"}),
            "father_name": forms.TextInput(attrs={"class":"form-control"}),
            "last_name": forms.TextInput(attrs={"class":"form-control"}),
            "email": forms.EmailInput(attrs={"class":"form-control",
                                             'type':'email',                                                                                         'required':'True'
                                             }),
            "phone": forms.TextInput(attrs={"class":"form-control",
                                                    'maxlength':'10',
                                                    'patterns':'07[0-9]{8}',
                                                    'required':True

                                            }),
            "address": forms.TextInput(attrs={"class":"form-control"}), 
            "DOB": forms.DateInput(attrs={"class":"form-control", "type":"date"}),
            "fees": forms.NumberInput(attrs = {"class": "form-control", "type":"number"}),

        }
    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if not phone.startswith("07"):
            raise ValidationError('لطفا با ۰۷ شماره باید شروع شود')
        elif len(phone)!=10:
            raise ValidationError("شماره تماس باید دقیقا ۱۰ رقم باشد")
        return phone

    def clean_email(self):
        email = self.cleaned_data['email']
        if Student.objects.filter(email = email).exclude(pk= self.instance.pk).exists():
            raise ValidationError('این ایمیل قبلا در دیتابیس ذخیره شده است')
        return email

    def clean(self):
        cleaned_data = super().clean()

        name = cleaned_data.get('name')
        father_name = cleaned_data.get('last_name')
        last_name = cleaned_data.get('last_name')

        if Student.objects.filter(
            name = name,
            father_name = father_name,
            last_name = last_name
        ).exists():
            raise ValidationError(f"محصل به این مشخصات قبلا ذخیره شده  {name} - {father_name} - {last_name}")
        return cleaned_data

