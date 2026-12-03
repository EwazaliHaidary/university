"""Run a local smoke-test server using a disposable fictional school database."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    with tempfile.TemporaryDirectory(prefix="school-smoke-") as directory:
        os.environ.update(
            DJANGO_SETTINGS_MODULE="footsal.settings",
            DJANGO_DATABASE_ENGINE="sqlite",
            DJANGO_DATABASE_PATH=str(Path(directory) / "smoke.sqlite3"),
            DJANGO_SECRET_KEY="fictional-smoke-test-key-only-1234567890",
            DJANGO_DEBUG="true",
            DJANGO_SSL_REDIRECT="false",
            DJANGO_SECURE_COOKIES="false",
            DJANGO_EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        )
        import django

        django.setup()
        from datetime import date
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections
        from Finance.models import TeacherSalaries, fee, paingFee
        from school.models import (
            AcademicYear,
            Assessment,
            Classroom,
            Enrollment,
            ResultPublication,
        )
        from school.tests_pdf_backup import sample_payload
        from students.models import Student
        from teacher.models import Teacher

        call_command("migrate", verbosity=0, interactive=False)
        user = get_user_model().objects.create_superuser(
            "smoke-fictional", "smoke@example.test", "Fictional-smoke-12345!"
        )
        student = Student.objects.create(
            name="شاگرد آزمایشی", last_name="نمونه", father_name="پدر", fees=1000
        )
        teacher = Teacher.objects.create(
            name="استاد آزمایشی",
            last_name="نمونه",
            subject="دری",
            address="نمونه",
            current_address="نمونه",
            email="teacher@example.test",
            phone="0700000088",
            salary=1000,
        )
        charge = fee.objects.create(
            student=student, fees=1000, total_fee=1000, month="حمل", year=1405
        )
        paingFee.objects.create(student_fee=charge, amount=400, created_by=user)
        TeacherSalaries.objects.create(
            teacher=teacher, amount=400, month="حمل", year=1405, created_by=user
        )
        year = AcademicYear.objects.create(
            name="سال آزمایشی", start_date=date(2026, 3, 21), end_date=date(2027, 3, 20)
        )
        classroom = Classroom.objects.create(grade=7, section="A")
        exam = Assessment.objects.create(year=year, name="آزمون")
        enrollment = Enrollment.objects.create(
            student=student, year=year, classroom=classroom
        )
        ResultPublication.objects.create(
            enrollment=enrollment,
            assessment=exam,
            version=1,
            payload=sample_payload(),
            published_by=user,
        )
        connections.close_all()
        print(
            "Fictional smoke server: http://127.0.0.1:8765/ (test credentials are defined in this script).",
            flush=True,
        )
        try:
            subprocess.run(
                [
                    sys.executable,
                    "manage.py",
                    "runserver",
                    "127.0.0.1:8765",
                    "--noreload",
                ],
                cwd=ROOT,
                env=os.environ.copy(),
                check=False,
            )
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
