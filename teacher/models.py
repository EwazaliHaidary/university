from django.conf import settings
from django.db import models


class Teacher(models.Model):
    name = models.CharField("نام", max_length=100)
    last_name = models.CharField("تخلص", max_length=100)
    subject = models.CharField("مضمون در سوابق قدیمی", max_length=100, blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teacher_profile",
        verbose_name="حساب ورود",
    )
    is_active = models.BooleanField("فعال", default=True)
    address = models.CharField("آدرس اصلی", max_length=255)
    current_address = models.CharField("آدرس فعلی", max_length=255)
    email = models.EmailField("ایمیل", unique=True)
    phone = models.CharField("شماره تماس", max_length=20, unique=True)
    salary = models.PositiveIntegerField("معاش")
    photo = models.ImageField("عکس", upload_to="teacher_photos/", blank=True, null=True)

    class Meta:
        ordering = ["name", "pk"]
        permissions = [("link_teacher_account", "Can link teacher to login account")]
        verbose_name = "استاد"
        verbose_name_plural = "استادان"

    def __str__(self):
        return f"{self.name} {self.last_name}"
