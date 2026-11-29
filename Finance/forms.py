from django import forms

from .models import MONTH_CHOICES, TeacherSalaries, fee, paingFee


class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class SalaryForm(StyledForm):
    class Meta:
        model = TeacherSalaries
        fields = ['teacher', 'academic_year', 'amount', 'month', 'year']


class StudentFees(StyledForm):
    class Meta:
        model = fee
        fields = ['student', 'academic_year', 'total_fee', 'month', 'year', 'pay_date']
        widgets = {'pay_date': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')}
        help_texts = {'pay_date': 'ورود تاریخ میلادی؛ نمایش تاریخ در سیستم به هجری شمسی است.'}

    def save(self, commit=True):
        self.instance.fees = self.cleaned_data['total_fee']
        return super().save(commit=commit)


class PaymentForm(StyledForm):
    def __init__(self, *args, charge, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.student_fee = charge

    class Meta:
        model = paingFee
        fields = ['amount', 'payment_date', 'note']
        widgets = {'payment_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class SalaryFilter(forms.Form):
    teacher = forms.ModelChoiceField(queryset=None, required=False, label='استاد')
    academic_year = forms.ModelChoiceField(queryset=None, required=False, label='سال تعلیمی')
    month = forms.ChoiceField(choices=[('', 'همه ماه‌ها')] + MONTH_CHOICES, required=False, label='ماه')
    year = forms.IntegerField(min_value=1200, max_value=2000, required=False, label='سال هجری شمسی')

    def __init__(self, *args, **kwargs):
        from teacher.models import Teacher
        from school.models import AcademicYear
        super().__init__(*args, **kwargs)
        self.fields['teacher'].queryset = Teacher.objects.order_by('name')
        self.fields['academic_year'].queryset = AcademicYear.objects.all()
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
