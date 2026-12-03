from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("students", "0002_school_records")]

    operations = [
        migrations.AlterModelOptions(
            "student",
            {
                "ordering": ["name", "pk"],
                "verbose_name": "شاگرد",
                "verbose_name_plural": "شاگردان",
            },
        ),
        migrations.AlterField(
            "student", "name", models.CharField("نام", max_length=100)
        ),
        migrations.AlterField(
            "student", "father_name", models.CharField("نام پدر", max_length=100)
        ),
        migrations.AlterField(
            "student", "last_name", models.CharField("تخلص", max_length=100)
        ),
        migrations.AlterField(
            "student",
            "phone",
            models.CharField("شماره تماس", max_length=100, blank=True),
        ),
        migrations.AlterField(
            "student", "address", models.CharField("آدرس", max_length=200, blank=True)
        ),
        migrations.AlterField(
            "student", "fees", models.PositiveBigIntegerField("فیس ماهانه", default=0)
        ),
        migrations.AlterField(
            "student",
            "DOB",
            models.DateField("تاریخ تولد (میلادی)", null=True, blank=True),
        ),
        migrations.AlterField(
            "student",
            "enrollment_date",
            models.DateField("تاریخ ثبت", auto_now_add=True),
        ),
    ]
