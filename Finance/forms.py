from django import forms
from django.core.exceptions import ValidationError
import jdatetime

from .models import TeacherSalaries
from .models import fee


current_year = jdatetime.date.today().year

YEAR_CHOICES = [
    (year, year)
    for year in range(current_year - 2, current_year + 4)
]

MONTH_CHOICES = [
    ("حمل", "حمل"),
    ("ثور", "ثور"),
    ("جوزا", "جوزا"),
    ("سرطان", "سرطان"),
    ("اسد", "اسد"),
    ("سنبله", "سنبله"),
    ("میزان", "میزان"),
    ("عقرب", "عقرب"),
    ("قوس", "قوس"),
    ("جدی", "جدی"),
    ("دلو", "دلو"),
    ("حوت", "حوت"),
]


class SalaryForm(forms.ModelForm):

    year = forms.ChoiceField(
        choices=YEAR_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select"
        })
    )

    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select"
        })
    )

    class Meta:
        model = TeacherSalaries
        fields = "__all__"

        widgets = {
            "teacher": forms.Select(attrs={
                "class": "form-select"
            }),

            "amount": forms.NumberInput(attrs={
                "class": "form-control"
            }),

            "pay_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date"
            }),
          
        }

    def clean(self):
        cleaned_data = super().clean()

        teacher = cleaned_data.get("teacher")
        year = cleaned_data.get("year")
        month = cleaned_data.get("month")

        if teacher and year and month:

            salaries = TeacherSalaries.objects.filter(
                teacher=teacher,
                year=year,
                month=month
            )

            # Ignore current record while updating
            if self.instance.pk:
                salaries = salaries.exclude(pk=self.instance.pk)

            if salaries.exists():
                raise ValidationError(
                    "برای این استاد در این ماه و سال معاش قبلاً ثبت شده است."
                )

        return cleaned_data

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")

        if amount is not None and amount <1000:
            raise ValidationError(
                "مقدار معاش باید بزرگتر از 1000  باشد."
            )

        return amount



# forms for fees of students 

class StudentFees(forms.ModelForm):
    year = forms.ChoiceField(
        choices=YEAR_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select"
        })
    )

    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget= forms.Select(attrs={
            "class":"form-select"
        })
    )

    class Meta:
        model  = fee
        fields = "__all__"

        widgets = {
                "student": forms.Select(attrs={
                    "class": "form-select"
                }),
                "fees": forms.NumberInput(attrs={
                    "class":"form-control"
                }),
                "pay_date": forms.DateInput(attrs={
                    "calss":"form-control"
                }),
    
        }
     

    def clean(self):
        cleaned_data = super().clean()

        student = cleaned_data.get("student")
        year = cleaned_data.get("year")
        month = cleaned_data.get("month")

        if student and year and month:

            fees = fee.objects.filter(
                student=student,
                year=year,
                month=month
            )

            # Ignore current record while updating
            if self.instance.pk:
                fees = fees.exclude(pk=self.instance.pk)

            if fees.exists():
                raise ValidationError(
                    "این محصل قبلا در این ماه و سال فیس پرداخت کرده است."
                )

        return cleaned_data
