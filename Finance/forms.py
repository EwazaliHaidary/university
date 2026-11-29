from django import forms
from django.forms.models import ModelChoiceIteratorValue

from school.jalali import use_jalali_fields
from students.models import Student

from .models import MONTH_CHOICES, TeacherSalaries, fee, paingFee


class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        use_jalali_fields(self)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class SalaryForm(StyledForm):
    class Meta:
        model = TeacherSalaries
        fields = ['teacher', 'employee', 'academic_year', 'amount', 'month', 'year']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['teacher'].queryset = self.fields['teacher'].queryset.filter(is_active=True)
        self.fields['employee'].queryset = self.fields['employee'].queryset.filter(is_active=True)
        self.fields['teacher'].help_text = 'یکی از دو بخش استاد یا کارمند را انتخاب کنید.'

    def clean(self):
        data = super().clean()
        if bool(data.get('teacher')) == bool(data.get('employee')):
            raise forms.ValidationError('تنها یک استاد یا یک کارمند را انتخاب کنید.')
        return data


class StudentFeeSelect(forms.Select):
    """Expose each student's base fee to the small form helper script."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if isinstance(value, ModelChoiceIteratorValue):
            option['attrs']['data-base-fee'] = value.instance.fees
        return option


class StudentFees(StyledForm):
    class Meta:
        model = fee
        fields = ['student', 'academic_year', 'total_fee', 'note', 'month', 'year', 'pay_date']
        widgets = {'student': StudentFeeSelect()}
        help_texts = {
            'total_fee': 'فیس اصلی شاگرد به‌صورت خودکار درج می‌شود.',
            'note': 'اگر مبلغ از فیس اصلی بیشتر باشد، دلیل یا توضیح را بنویسید.',
            'pay_date': 'تاریخ و ساعت را به تقویم هجری شمسی وارد کنید.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = Student.objects.filter(status=Student.Status.ACTIVE)

    def clean(self):
        data = super().clean()
        student = data.get('student')
        total_fee = data.get('total_fee')
        if student:
            # Keep an immutable snapshot of the student's base fee on the charge.
            self.instance.fees = student.fees
        if student and total_fee is not None and total_fee > student.fees and not data.get('note', '').strip():
            self.add_error('note', 'برای مبلغ بیشتر از فیس اصلی، نوشتن توضیحات الزامی است.')
        return data

    def save(self, commit=True):
        self.instance.fees = self.cleaned_data['student'].fees
        return super().save(commit=commit)


class PaymentForm(StyledForm):
    def __init__(self, *args, charge, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.student_fee = charge

    class Meta:
        model = paingFee
        fields = ['amount', 'payment_date', 'note']


class SalaryFilter(forms.Form):
    teacher = forms.ModelChoiceField(queryset=None, required=False, label='استاد')
    employee = forms.ModelChoiceField(queryset=None, required=False, label='کارمند')
    academic_year = forms.ModelChoiceField(queryset=None, required=False, label='سال تعلیمی')
    month = forms.ChoiceField(choices=[('', 'همه ماه‌ها')] + MONTH_CHOICES, required=False, label='ماه')
    year = forms.IntegerField(min_value=1200, max_value=2000, required=False, label='سال هجری شمسی')

    def __init__(self, *args, **kwargs):
        from Employee.models import Employee
        from teacher.models import Teacher
        from school.models import AcademicYear
        super().__init__(*args, **kwargs)
        self.fields['teacher'].queryset = Teacher.objects.order_by('name')
        self.fields['employee'].queryset = Employee.objects.order_by('name')
        self.fields['academic_year'].queryset = AcademicYear.objects.all()
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
