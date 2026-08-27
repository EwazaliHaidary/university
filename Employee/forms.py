from django import forms
from .models import Employee

class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = "__all__"
        widgets = {
            "name": forms.TextInput(attrs={'class':"form-control"}),
            'last_name':forms.TextInput(attrs={'class':'form-control'}),
            'old_address':forms.TextInput(attrs={'class':'form-control'}),
            'current_address':forms.TextInput(attrs={'class':'form-control'}),
            'DOB':forms.DateInput(attrs={'class':'form-control date'}),
            'phone':forms.NumberInput(attrs={'class':'form-control'}),
            'email':forms.EmailInput(attrs={'class':'form-control'}),
            'photo':forms.FileInput(attrs ={'class':'form-control'})
        }
    def clean_phone(self):
        phone = self.cleaned_data['phone']

        if len(phone)!=10:
            raise forms.ValidationError("پیام: لطفا شماره ۱۰ رقمی وارد کنید")

        if not phone.startswith('07'):
            raise forms.ValidationError(
                "  پیام:‌ شماره شما باید با ۰۷ شروع شود "
            )

        return phone
