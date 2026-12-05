from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models, transaction
from django.db.models import Q, F


class ValidatedModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class SchoolSettings(ValidatedModel):
    name = models.CharField("نام مکتب", max_length=200, default="مکتب")
    logo = models.ImageField("نشان مکتب", upload_to="school/", blank=True)
    address = models.CharField("آدرس", max_length=300, blank=True)
    phone = models.CharField("تماس", max_length=40, blank=True)
    email = models.EmailField("ایمیل", blank=True)
    print_details = models.TextField("جزئیات چاپ", blank=True)
    overall_pass_percentage = models.DecimalField(
        "فیصدی کامیابی عمومی",
        max_digits=5,
        decimal_places=2,
        default=40,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    require_all_subjects = models.BooleanField(
        "کامیابی در تمام مضامین الزامی است", default=True
    )

    def save(self, *args, **kwargs):
        self.pk = 1
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class AcademicYear(ValidatedModel):
    name = models.CharField("سال تعلیمی", max_length=30, unique=True)
    start_date = models.DateField("شروع (میلادی)")
    end_date = models.DateField("پایان (میلادی)")
    is_active = models.BooleanField("سال فعال", default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")), name="school_year_dates"
            ),
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="school_one_active_year",
            ),
        ]

    def save(self, *args, **kwargs):
        # The partial unique constraint allows only one active year. Deactivate
        # the previous year in the same transaction before activating this one.
        with transaction.atomic():
            if self.is_active:
                AcademicYear.objects.filter(is_active=True).exclude(pk=self.pk).update(
                    is_active=False
                )
            return super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Classroom(ValidatedModel):
    grade = models.PositiveSmallIntegerField(
        "صنف", validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    section = models.CharField("شعبه", max_length=20, blank=True, default="")
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["grade", "section"]
        constraints = [
            models.UniqueConstraint(
                fields=["grade", "section"], name="school_unique_class"
            )
        ]

    def __str__(self):
        return f"{self.grade}-{self.section}" if self.section else str(self.grade)


class Subject(ValidatedModel):
    name = models.CharField("نام مضمون", max_length=100)
    code = models.CharField("کود", max_length=30, unique=True)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Course(ValidatedModel):
    year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, verbose_name="سال تعلیمی"
    )
    classroom = models.ForeignKey(
        Classroom, on_delete=models.PROTECT, verbose_name="صنف"
    )
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, verbose_name="مضمون")
    weight = models.DecimalField(
        "وزن مضمون",
        max_digits=6,
        decimal_places=2,
        default=1,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["year", "classroom", "subject"], name="school_unique_course"
            ),
            models.CheckConstraint(
                condition=Q(weight__gt=0), name="school_course_weight"
            ),
        ]

    def clean(self):
        if self.pk and (
            self.assignments.exists()
            or Grade.objects.filter(course_id=self.pk).exists()
            or GradeSheet.objects.filter(course_id=self.pk).exists()
        ):
            old = Course.objects.get(pk=self.pk)
            if any(
                getattr(old, field) != getattr(self, field)
                for field in ["year_id", "classroom_id", "subject_id", "weight"]
            ):
                raise ValidationError(
                    "مضمون دارای توظیف یا نمره است؛ ساختار و وزن آن قابل تغییر نیست."
                )

    def __str__(self):
        return f"{self.year} / {self.classroom} / {self.subject}"


class TeacherAssignment(ValidatedModel):
    teacher = models.ForeignKey(
        "teacher.Teacher", on_delete=models.PROTECT, verbose_name="استاد"
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="assignments",
        verbose_name="مضمون صنف",
    )
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["course"],
                condition=Q(is_active=True),
                name="school_one_active_assignment",
            ),
        ]

    def clean(self):
        if self.pk:
            old = TeacherAssignment.objects.get(pk=self.pk)
            if old.teacher_id != self.teacher_id or old.course_id != self.course_id:
                raise ValidationError(
                    "استاد یا مضمون توظیف تاریخی تغییر نمی‌کند؛ توظیف قبلی را غیرفعال و توظیف تازه بسازید."
                )

    def __str__(self):
        return f"{self.teacher} — {self.course}"

    def delete(self, *args, **kwargs):
        raise ValidationError("توظیف تاریخی حذف نمی‌شود؛ آن را غیرفعال کنید.")


class Enrollment(ValidatedModel):
    STATUS = [
        ("active", "فعال"),
        ("promoted", "ارتقا یافته"),
        ("transferred", "تبدیل‌شده"),
        ("graduated", "فارغ"),
    ]
    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name="شاگرد",
    )
    year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, verbose_name="سال تعلیمی"
    )
    classroom = models.ForeignKey(
        Classroom, on_delete=models.PROTECT, verbose_name="صنف"
    )
    status = models.CharField("وضعیت", max_length=20, choices=STATUS, default="active")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "year"], name="school_unique_enrollment"
            )
        ]

    def clean(self):
        if self.pk:
            old = Enrollment.objects.get(pk=self.pk)
            if any(
                getattr(old, f) != getattr(self, f)
                for f in ["student_id", "year_id", "classroom_id"]
            ):
                raise ValidationError(
                    "هویت ثبت‌نام قابل تغییر نیست؛ ثبت‌نام سال بعد را جدا بسازید."
                )

    def __str__(self):
        return f"{self.student} / {self.classroom} / {self.year}"


class Assessment(ValidatedModel):
    year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, verbose_name="سال تعلیمی"
    )
    name = models.CharField("دورهٔ امتحان", max_length=100)
    max_marks = models.DecimalField(
        "حداکثر نمره",
        max_digits=6,
        decimal_places=2,
        default=100,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    passing_marks = models.DecimalField(
        "حد کامیابی",
        max_digits=6,
        decimal_places=2,
        default=40,
        validators=[MinValueValidator(0)],
    )
    weight = models.DecimalField(
        "وزن در نتیجهٔ سالانه",
        max_digits=6,
        decimal_places=2,
        default=1,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    required = models.BooleanField("برای نتیجهٔ سالانه الزامی است", default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["year", "name"], name="school_unique_assessment"
            ),
            models.CheckConstraint(
                condition=Q(
                    max_marks__gt=0,
                    passing_marks__gte=0,
                    passing_marks__lte=F("max_marks"),
                    weight__gt=0,
                ),
                name="school_assessment_limits",
            ),
        ]

    def clean(self):
        if self.pk and hasattr(self, 'annual_component') and not getattr(self, '_annual_policy_sync', False):
            old = Assessment.objects.get(pk=self.pk)
            if any(getattr(old, field) != getattr(self, field) for field in ('year_id', 'name', 'max_marks', 'passing_marks', 'weight', 'required')):
                raise ValidationError('سنجهٔ سالانه فقط از قواعد نمره‌دهی تغییر می‌کند.')
        if self.pk and Grade.objects.filter(assessment_id=self.pk).exists():
            old = Assessment.objects.get(pk=self.pk)
            if any(
                getattr(old, f) != getattr(self, f)
                for f in ["year_id", "max_marks", "passing_marks", "weight", "required"]
            ):
                raise ValidationError("پس از ورود نمره، قواعد امتحان قفل می‌شود.")

    def __str__(self):
        if self.pk:
            component = getattr(self, 'annual_component', None)
            if component:
                label = dict((key, label) for key, label, _ in ANNUAL_COMPONENTS).get(component.key, component.key)
                return f'{self.year} / {component.subject} / {label}'
        return f"{self.year} / {self.name}"


class GradeSheet(ValidatedModel):
    STATES = [("draft", "پیش‌نویس"), ("review", "برای بررسی"), ("published", "نشرشده")]
    course = models.ForeignKey(Course, on_delete=models.PROTECT)
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT)
    state = models.CharField(max_length=12, choices=STATES, default="draft")
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["course", "assessment"], name="school_unique_sheet"
            )
        ]
        permissions = [
            ("enter_grades", "ورود نمرات موظف"),
            ("publish_results", "بررسی و نشر نتایج"),
            ("view_results", "مشاهدهٔ نتایج مکتب"),
            ("manage_school", "مدیریت ساختار مکتب"),
        ]

    def clean(self):
        if (
            self.course_id
            and self.assessment_id
            and self.course.year_id != self.assessment.year_id
        ):
            raise ValidationError("سال مضمون و امتحان یکسان نیست.")

    def __str__(self):
        return f"{self.course} / {self.assessment}"

    def delete(self, *args, **kwargs):
        raise ValidationError("جدول نمرات تاریخی حذف نمی‌شود.")


class Grade(ValidatedModel):
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.PROTECT, related_name="grades"
    )
    course = models.ForeignKey(Course, on_delete=models.PROTECT)
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT)
    marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "course", "assessment"],
                name="school_unique_grade",
            ),
            models.CheckConstraint(
                condition=Q(marks__isnull=True) | Q(marks__gte=0),
                name="school_nonnegative_grade",
            ),
        ]

    def clean(self):
        if self.enrollment_id and self.course_id and self.assessment_id:
            if (
                self.enrollment.year_id != self.course.year_id
                or self.enrollment.classroom_id != self.course.classroom_id
                or self.assessment.year_id != self.course.year_id
            ):
                raise ValidationError("شاگرد در این صنف و سال شامل نیست.")
            if self.marks is not None and self.marks > self.assessment.max_marks:
                raise ValidationError("نمره از حد مجاز بیشتر است.")

    def save(self, *args, **kwargs):
        if not getattr(self, "_authorized_write", False):
            raise ValidationError("ثبت نمره تنها از مسیر ورود نمرات مجاز است.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("نمرات تاریخی حذف نمی‌شوند.")


class GradeAudit(models.Model):
    sheet = models.ForeignKey(GradeSheet, on_delete=models.PROTECT)
    enrollment = models.ForeignKey(
        Enrollment, null=True, blank=True, on_delete=models.PROTECT
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=30)
    old_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    new_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def delete(self, *args, **kwargs):
        raise ValidationError("سابقهٔ تغییر نمره حذف نمی‌شود.")


class ResultPublication(models.Model):
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.PROTECT, related_name="publications"
    )
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    payload = models.JSONField()
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    published_at = models.DateTimeField(auto_now_add=True)
    current = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "assessment", "version"],
                name="school_publication_version",
            ),
            models.UniqueConstraint(
                fields=["enrollment", "assessment"],
                condition=Q(current=True),
                name="school_current_publication",
            ),
        ]

    def delete(self, *args, **kwargs):
        raise ValidationError("نسخهٔ نشرشدهٔ نتیجه حذف نمی‌شود.")


class Attendance(ValidatedModel):
    STATUS = [
        ("present", "حاضر"),
        ("absent", "غایب"),
        ("late", "ناوقت"),
        ("excused", "رخصت"),
    ]
    enrollment = models.ForeignKey(
        Enrollment, on_delete=models.PROTECT, related_name="attendance"
    )
    date = models.DateField("تاریخ (میلادی)")
    status = models.CharField("وضعیت", max_length=10, choices=STATUS)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "date"], name="school_attendance_date"
            )
        ]

    def clean(self):
        if (
            self.enrollment_id
            and self.date
            and not self.enrollment.year.start_date
            <= self.date
            <= self.enrollment.year.end_date
        ):
            raise ValidationError("تاریخ حاضری خارج از سال تعلیمی است.")


class TimetableEntry(ValidatedModel):
    DAYS = [
        (0, "شنبه"),
        (1, "یکشنبه"),
        (2, "دوشنبه"),
        (3, "سه‌شنبه"),
        (4, "چهارشنبه"),
        (5, "پنجشنبه"),
        (6, "جمعه"),
    ]
    assignment = models.ForeignKey(
        TeacherAssignment, on_delete=models.PROTECT, verbose_name="استاد و مضمون"
    )
    weekday = models.PositiveSmallIntegerField("روز", choices=DAYS)
    start_time = models.TimeField("شروع")
    end_time = models.TimeField("پایان")
    room = models.CharField("اتاق", max_length=40, blank=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="school_timetable_times"
            )
        ]

    def clean(self):
        if not (self.assignment_id and self.start_time and self.end_time):
            return
        others = TimetableEntry.objects.filter(
            weekday=self.weekday,
            assignment__course__year=self.assignment.course.year,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).exclude(pk=self.pk)
        collision = Q(
            assignment__course__classroom=self.assignment.course.classroom
        ) | Q(assignment__teacher=self.assignment.teacher)
        if self.room:
            collision |= Q(room=self.room)
        if others.filter(collision).exists():
            raise ValidationError(
                "زمان استاد، صنف یا اتاق با تقسیم اوقات موجود تداخل دارد."
            )


ANNUAL_COMPONENTS = (
    ('midyear', 'امتحان وسط سال', 'midyear_max'),
    ('annual', 'امتحان سالانه', 'annual_max'),
    ('activity', 'فعالیت صنفی', 'activity_max'),
    ('homework', 'کار خانگی', 'homework_max'),
)


class AnnualLimits(models.Model):
    midyear_max = models.DecimalField('حداکثر امتحان وسط سال', max_digits=5, decimal_places=2, default=20, validators=[MinValueValidator(Decimal('0.01'))])
    annual_max = models.DecimalField('حداکثر امتحان سالانه', max_digits=5, decimal_places=2, default=60, validators=[MinValueValidator(Decimal('0.01'))])
    activity_max = models.DecimalField('حداکثر فعالیت صنفی', max_digits=5, decimal_places=2, default=10, validators=[MinValueValidator(Decimal('0.01'))])
    homework_max = models.DecimalField('حداکثر کار خانگی', max_digits=5, decimal_places=2, default=10, validators=[MinValueValidator(Decimal('0.01'))])
    subject_pass = models.DecimalField('حداقل نمرهٔ نهایی مضمون', max_digits=5, decimal_places=2, default=40, validators=[MinValueValidator(0), MaxValueValidator(100)])

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        values = [getattr(self, field) for _, _, field in ANNUAL_COMPONENTS]
        if all(value is not None for value in values) and sum(values) != Decimal('100'):
            raise ValidationError('مجموع حد اکثر چهار بخش باید دقیقاً ۱۰۰ باشد.')
        if any(value is not None and value <= 0 for value in values):
            raise ValidationError('حد اکثر هر بخش باید بیشتر از صفر باشد.')
        if self.subject_pass is not None and not 0 <= self.subject_pass <= 100:
            raise ValidationError({'subject_pass': 'حد کامیابی باید بین صفر و ۱۰۰ باشد.'})


class AnnualPolicy(AnnualLimits):
    year = models.OneToOneField(AcademicYear, on_delete=models.PROTECT, related_name='annual_policy', verbose_name='سال تعلیمی')
    overall_pass = models.DecimalField('حداقل فیصدی عمومی', max_digits=5, decimal_places=2, default=40, validators=[MinValueValidator(0), MaxValueValidator(100)])
    require_all_subjects = models.BooleanField('کامیابی در همهٔ مضامین الزامی است', default=True)
    version = models.PositiveIntegerField(default=1, editable=False)

    def clean(self):
        super().clean()
        if self.overall_pass is not None and not 0 <= self.overall_pass <= 100:
            raise ValidationError({'overall_pass': 'فیصدی باید بین صفر و ۱۰۰ باشد.'})
        if self.pk and Grade.objects.filter(assessment__annual_component__policy_id=self.pk).exists():
            old = type(self).objects.get(pk=self.pk)
            fields = ['year_id', 'midyear_max', 'annual_max', 'activity_max', 'homework_max', 'subject_pass', 'overall_pass', 'require_all_subjects']
            if any(getattr(old, field) != getattr(self, field) for field in fields):
                raise ValidationError('پس از ثبت نمره، قواعد این سال قفل است؛ برای سال بعد قواعد تازه بسازید.')
        if self.pk and type(self).objects.get(pk=self.pk).year_id != self.year_id:
            raise ValidationError('سال قواعد موجود تغییر نمی‌کند.')

    def save(self, *args, **kwargs):
        if not getattr(self, '_authorized_policy', False):
            raise ValidationError('قواعد فقط از مسیر تنظیمات مجاز ذخیره می‌شوند.')
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('قواعد سالانه حذف نمی‌شوند.')

    def __str__(self):
        return f'{self.year} / v{self.version}'


class AnnualSubjectRule(AnnualLimits):
    policy = models.ForeignKey(AnnualPolicy, on_delete=models.PROTECT, related_name='subject_rules')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, verbose_name='مضمون')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['policy', 'subject'], name='school_annual_subject_rule')]

    def clean(self):
        super().clean()
        if self.policy_id and Grade.objects.filter(assessment__annual_component__policy_id=self.policy_id).exists():
            if not self.pk:
                raise ValidationError('پس از ثبت نمره، قواعد این سال قفل است.')
            old = type(self).objects.get(pk=self.pk)
            if any(getattr(old, field) != getattr(self, field) for field in ('policy_id', 'subject_id', 'midyear_max', 'annual_max', 'activity_max', 'homework_max', 'subject_pass')):
                raise ValidationError('پس از ثبت نمره، قواعد این سال قفل است.')

    def save(self, *args, **kwargs):
        if not getattr(self, '_authorized_policy', False):
            raise ValidationError('قواعد فقط از مسیر تنظیمات مجاز ذخیره می‌شوند.')
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('قواعد مضمون حذف نمی‌شوند.')


class AnnualComponent(models.Model):
    policy = models.ForeignKey(AnnualPolicy, on_delete=models.PROTECT, related_name='components')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    key = models.CharField(max_length=20, choices=[(key, label) for key, label, _ in ANNUAL_COMPONENTS])
    assessment = models.OneToOneField(Assessment, on_delete=models.PROTECT, related_name='annual_component')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['policy', 'subject', 'key'], name='school_annual_component_key')]


class AnnualPublicationQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError('نسخهٔ سالانه قابل تغییر نیست.')

    def delete(self):
        raise ValidationError('نسخهٔ سالانه حذف نمی‌شود.')

    def bulk_update(self, *args, **kwargs):
        raise ValidationError('نسخهٔ سالانه قابل تغییر نیست.')

    def bulk_create(self, *args, **kwargs):
        raise ValidationError('نسخهٔ سالانه فقط از مسیر نشر ثبت می‌شود.')

    def _supersede(self):
        return super().update(current=False)


class AnnualPublication(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT, related_name='annual_publications')
    version = models.PositiveIntegerField()
    payload = models.JSONField()
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    published_at = models.DateTimeField(auto_now_add=True)
    correction_reason = models.TextField(blank=True)
    current = models.BooleanField(default=True)
    objects = AnnualPublicationQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'version'], name='school_annual_publication_version'),
            models.UniqueConstraint(fields=['enrollment'], condition=Q(current=True), name='school_annual_publication_current'),
        ]

    def save(self, *args, **kwargs):
        if self.pk or not getattr(self, '_authorized_publish', False):
            raise ValidationError('نسخهٔ سالانه فقط از مسیر نشر ثبت می‌شود و تغییر نمی‌کند.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('نسخهٔ سالانه حذف نمی‌شود.')
