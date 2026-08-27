from django import forms
from .models import Teacher
from django.core.exceptions import ValidationError
class TeacherForm(forms.ModelForm):
    class Meta:
        model = Teacher
        fields = "__all__"
        widgets ={
            'name': forms.TextInput(attrs={'class':'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'subject': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
            'current_address': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control','maxlength':'10'}),
            'salary': forms.NumberInput(attrs={'class': 'form-control'}),
            'photo':forms.FileInput(attrs={'class': 'form-control'}),
    
        }
    def clean_email(self):
        email = self.cleaned_data['email']
        if Teacher.objects.filter(email = email).exclude(pk = self.instance.pk).exists():
            raise ValidationError("این ایمیل قبلا در دیتابیس ذخیره شده است")
        return email

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if Teacher.objects.filter(phone = phone).exclude(pk = self.instance.pk).exists():
            raise ValidationError("این شماره تماس قبلا در دیتابیس ذخیره شده است لطفا شماره دیگری وارد نمایید!")
        if not phone.isdigit():
            raise ValidationError("شماره تلفن باید عدد باشد لطفا ارقام عددی وارد کنید!")
        elif not phone.startswith("07"):
            raise ValidationError("شماره تلفن را با ۰۷ شروع کنید")
        elif len(phone)!=10:
            raise ValidationError("شماره تلفن باید دقیقا ۱۰ رقم باشد")
        return phone


# salary validation 
    def clean_salary(self):
        salary = self.cleaned_data['salary']
        if salary <= 1000:
            raise ValidationError("لطفا عدد مثبت و بزرگتر از ۱۰۰۰ وارد کنید")
        if salary >=100000:
            raise ValidationError("مقدار که شما وارد نمودید خارج از محدوده شرکت است")
        return salary