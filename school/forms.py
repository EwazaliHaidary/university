from django import forms

from .jalali import JalaliDateField, use_jalali_fields
from .models import (
    AcademicYear,
    Assessment,
    Classroom,
    Course,
    Enrollment,
    SchoolSettings,
    Subject,
    TeacherAssignment,
    TimetableEntry,
    AnnualPolicy,
    AnnualSubjectRule,
)

SETUP_MODELS = {
    "settings": (SchoolSettings, "تنظیمات مکتب"),
    "years": (AcademicYear, "سال‌های تعلیمی"),
    "classes": (Classroom, "صنف‌ها و شعبه‌ها"),
    "subjects": (Subject, "مضامین"),
    "courses": (Course, "مضامین هر صنف"),
    "assignments": (TeacherAssignment, "توظیف استادان"),
    "enrollments": (Enrollment, "شمولیت شاگردان"),
    "assessments": (Assessment, "امتحانات و قواعد نمره‌دهی"),
    "timetable": (TimetableEntry, "تقسیم اوقات"),
}


class SchoolForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        use_jalali_fields(self)
        for field in self.fields.values():
            if isinstance(field, forms.TimeField):
                field.widget = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
            if isinstance(field, forms.BooleanField):
                field.widget.attrs["class"] = "form-check-input"
            elif field.widget.attrs.get("data-jalali"):
                field.widget.attrs["class"] = "form-control jalali-input"
            else:
                field.widget.attrs["class"] = "form-control"


class AnnualPolicyForm(SchoolForm):
    class Meta:
        model = AnnualPolicy
        fields = ['year', 'midyear_max', 'annual_max', 'activity_max', 'homework_max', 'subject_pass', 'overall_pass', 'require_all_subjects']


class AnnualSubjectRuleForm(SchoolForm):
    class Meta:
        model = AnnualSubjectRule
        fields = ['subject', 'midyear_max', 'annual_max', 'activity_max', 'homework_max', 'subject_pass']


class FilterForm(forms.Form):
    year = forms.ModelChoiceField(
        label="سال تعلیمی", queryset=AcademicYear.objects.all()
    )
    classroom = forms.ModelChoiceField(
        label="صنف و شعبه", queryset=Classroom.objects.all()
    )
    assessment = forms.ModelChoiceField(
        label="امتحان", queryset=Assessment.objects.filter(annual_component__isnull=True), required=False
    )

    def clean(self):
        data = super().clean()
        if (
            data.get("assessment")
            and data.get("year")
            and data["assessment"].year_id != data["year"].pk
        ):
            raise forms.ValidationError("امتحان مربوط به سال انتخاب‌شده نیست.")
        return data


class AttendanceFilterForm(FilterForm):
    date = JalaliDateField(label="تاریخ حاضری (جلالی)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop("assessment")


class PromotionForm(FilterForm):
    target_year = forms.ModelChoiceField(
        label="سال مقصد", queryset=AcademicYear.objects.all()
    )
    target_class = forms.ModelChoiceField(
        label="صنف مقصد", queryset=Classroom.objects.filter(is_active=True)
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop("assessment")
