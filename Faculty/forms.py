from django import forms
from django.core.exceptions import ValidationError
from school.jalali import use_jalali_fields

from .models import Faculty, Departments


class FacultyForm(forms.ModelForm):
    class Meta:
        model = Faculty
        fields = "__all__"
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "faculty name",
                    "id": "name",
                }
            ),
            "code": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "faculty code"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "placeholder": "faculty description",
                    "row": "3",
                }
            ),
            "Established_year": forms.DateInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Established date",
                    "type": "Date",
                }
            ),
            "Dean": forms.Select(
                attrs={"class": "form-control", "placeholder": "select a dean"}
            ),
            "status": forms.CheckboxInput(
                attrs={
                    "class": "form-checkbox",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        use_jalali_fields(self)

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Faculty.objects.filter(name=name).exclude(pk=self.instance.pk).exists():
            raise ValidationError("قبلا دانشکده یی با این اسم ذخره شده!")
        return name

    def clean_Dean(self):
        dean = self.cleaned_data["Dean"]
        print(dean)
        if Faculty.objects.filter(Dean=dean).exclude(pk=self.instance.pk).exists():
            raise ValidationError(
                "این شخص قبل در دانشکده دیگری بحیث رئیس  دانشکده ثبت شده است!"
            )
        return dean

    def clean_code(self):
        code = self.cleaned_data["code"]
        if Faculty.objects.filter(code=code).exclude(pk=self.instance.pk).exists():
            raise ValidationError("این کد قبلا ذخیره شده است")
        return code
