from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("Employee", "0001_initial")]

    operations = [
        migrations.AddField(
            "employee", "is_active", models.BooleanField("فعال", default=True)
        ),
    ]
