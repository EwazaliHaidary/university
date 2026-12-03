import uuid

from django.db import models


def admission_number():
    return f"ST-{uuid.uuid4().hex[:16].upper()}"


class Student(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "فعال"
        TRANSFERRED = "transferred", "انتقال‌شده"
        GRADUATED = "graduated", "فارغ‌شده"
        INACTIVE = "inactive", "غیرفعال"

    admission_number = models.CharField(
        "نمبر اساس",
        max_length=24,
        unique=True,
        default=admission_number,
        editable=False,
    )
    name = models.CharField("نام", max_length=100)
    father_name = models.CharField("نام پدر", max_length=100)
    last_name = models.CharField("تخلص", max_length=100)
    email = models.EmailField("ایمیل اختیاری", unique=True, null=True, blank=True)
    phone = models.CharField("شماره تماس", max_length=100, blank=True)
    guardian_name = models.CharField("نام سرپرست", max_length=150, blank=True)
    guardian_phone = models.CharField("شماره تماس سرپرست", max_length=30, blank=True)
    address = models.CharField("آدرس", max_length=200, blank=True)
    fees = models.PositiveBigIntegerField("فیس ماهانه", default=0)
    DOB = models.DateField("تاریخ تولد (میلادی)", null=True, blank=True)
    enrollment_date = models.DateField("تاریخ ثبت", auto_now_add=True)
    status = models.CharField(
        "وضعیت", max_length=16, choices=Status.choices, default=Status.ACTIVE
    )

    class Meta:
        ordering = ["name", "pk"]
        unique_together = ("name", "father_name", "last_name")
        verbose_name = "شاگرد"
        verbose_name_plural = "شاگردان"

    def save(self, *args, **kwargs):
        self.email = self.email or None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} {self.last_name} — {self.admission_number}"
