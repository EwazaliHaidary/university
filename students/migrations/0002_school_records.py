from django.db import migrations, models

import students.models


def assign_admission_numbers(apps, schema_editor):
    Student = apps.get_model("students", "Student")
    for student in (
        Student.objects.using(schema_editor.connection.alias).all().iterator()
    ):
        student.admission_number = f"ST-{student.pk:06d}"
        student.save(update_fields=["admission_number"])
    Student.objects.using(schema_editor.connection.alias).filter(email="").update(
        email=None
    )


class Migration(migrations.Migration):
    dependencies = [("students", "0001_initial")]

    operations = [
        migrations.AddField(
            "student",
            "admission_number",
            models.CharField(max_length=24, null=True, editable=False),
        ),
        migrations.AlterField(
            "student",
            "email",
            models.EmailField("ایمیل اختیاری", unique=True, null=True, blank=True),
        ),
        migrations.RunPython(assign_admission_numbers, migrations.RunPython.noop),
        migrations.AlterField(
            "student",
            "admission_number",
            models.CharField(
                "نمبر اساس",
                max_length=24,
                unique=True,
                default=students.models.admission_number,
                editable=False,
            ),
        ),
        migrations.AddField(
            "student",
            "guardian_name",
            models.CharField("نام سرپرست", max_length=150, blank=True),
        ),
        migrations.AddField(
            "student",
            "guardian_phone",
            models.CharField("شماره تماس سرپرست", max_length=30, blank=True),
        ),
        migrations.AddField(
            "student",
            "status",
            models.CharField(
                "وضعیت",
                max_length=16,
                default="active",
                choices=[
                    ("active", "فعال"),
                    ("transferred", "انتقال‌شده"),
                    ("graduated", "فارغ‌شده"),
                    ("inactive", "غیرفعال"),
                ],
            ),
        ),
    ]
