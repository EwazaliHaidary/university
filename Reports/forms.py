from django import forms

from Finance.models import MONTH_CHOICES, current_shamsi_year
from school.models import AcademicYear


class FeeReportFilter(forms.Form):
    academic_year = forms.ModelChoiceField(
        queryset=AcademicYear.objects.all(),
        required=False,
        label="سال تعلیمی",
    )
    year = forms.IntegerField(
        min_value=1200,
        max_value=2000,
        initial=current_shamsi_year,
        label="سال هجری شمسی",
    )
    month = forms.ChoiceField(
        choices=[("", "گزارش سالانه")] + MONTH_CHOICES,
        required=False,
        label="ماه",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
