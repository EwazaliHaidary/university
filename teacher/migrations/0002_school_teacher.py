from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("teacher", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(
            "teacher",
            {
                "ordering": ["name", "pk"],
                "permissions": [
                    ("link_teacher_account", "Can link teacher to login account")
                ],
                "verbose_name": "استاد",
                "verbose_name_plural": "استادان",
            },
        ),
        migrations.AddField(
            "teacher", "is_active", models.BooleanField("فعال", default=True)
        ),
        migrations.AddField(
            "teacher",
            "user",
            models.OneToOneField(
                to=settings.AUTH_USER_MODEL,
                on_delete=django.db.models.deletion.SET_NULL,
                null=True,
                blank=True,
                related_name="teacher_profile",
                verbose_name="حساب ورود",
            ),
        ),
        migrations.AlterField(
            "teacher", "name", models.CharField("نام", max_length=100)
        ),
        migrations.AlterField(
            "teacher", "last_name", models.CharField("تخلص", max_length=100)
        ),
        migrations.AlterField(
            "teacher",
            "subject",
            models.CharField("مضمون در سوابق قدیمی", max_length=100, blank=True),
        ),
        migrations.AlterField(
            "teacher", "address", models.CharField("آدرس اصلی", max_length=255)
        ),
        migrations.AlterField(
            "teacher", "current_address", models.CharField("آدرس فعلی", max_length=255)
        ),
        migrations.AlterField(
            "teacher", "email", models.EmailField("ایمیل", unique=True)
        ),
        migrations.AlterField(
            "teacher",
            "phone",
            models.CharField("شماره تماس", max_length=20, unique=True),
        ),
        migrations.AlterField("teacher", "salary", models.PositiveIntegerField("معاش")),
        migrations.AlterField(
            "teacher",
            "photo",
            models.ImageField(
                "عکس", upload_to="teacher_photos/", blank=True, null=True
            ),
        ),
    ]
