import hashlib
import io
import json
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from students.models import Student
from .backup import BackupError, create_backup, restore_backup, validate_backup
from .models import AcademicYear, Assessment, Classroom, Enrollment, ResultPublication
from .pdf import build_report_pdf


def sample_payload(admission="ST-PDF-001", name="احمد", subject_count=4):
    return {
        "school": {
            "name": "مکتب دانش",
            "address": "کابل، افغانستان",
            "phone": "0700000000",
            "print_details": "تعلیم، دانش و آیندهٔ روشن",
            "logo": "",
        },
        "student": {
            "name": name,
            "last_name": "احمدی",
            "father_name": "محمد",
            "admission_number": admission,
        },
        "classroom": "7-A",
        "year": "1405",
        "assessment": "امتحان نهایی",
        "rows": [
            {
                "subject": f"ریاضی {index + 1}",
                "marks": "75.00",
                "maximum": "100.00",
                "passed": True,
                "weight": "1",
            }
            for index in range(subject_count)
        ],
        "total": str(subject_count * 75),
        "maximum": str(subject_count * 100),
        "percentage": "75.00",
        "passed": True,
    }


class PdfRenderingTests(SimpleTestCase):
    def publication(self, pk=1, **kwargs):
        return SimpleNamespace(
            pk=pk,
            version=1,
            published_at=timezone.now(),
            payload=sample_payload(**kwargs),
        )

    def test_single_report_embeds_font_and_contains_identifier(self):
        with build_report_pdf([self.publication()]) as stream:
            document = PdfReader(stream)
            self.assertEqual(len(document.pages), 1)
            self.assertIn("ST-PDF-001", document.pages[0].extract_text())
            fonts = document.pages[0]["/Resources"]["/Font"].get_object().values()
            embedded = [font.get_object().get("/FontDescriptor") for font in fonts]
            self.assertTrue(
                any(item and "/FontFile2" in item.get_object() for item in embedded)
            )

    def test_long_report_continues_and_next_student_starts_new_page(self):
        records = [
            self.publication(subject_count=80),
            self.publication(pk=2, admission="ST-PDF-002"),
        ]
        with build_report_pdf(iter(records)) as stream:
            document = PdfReader(stream)
            self.assertGreater(len(document.pages), 2)
            self.assertIn("ST-PDF-002", document.pages[-1].extract_text())
            self.assertNotIn("ST-PDF-001", document.pages[-1].extract_text())
            self.assertIn("ST-PDF-001", document.pages[-2].extract_text())


class PublishedReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = get_user_model().objects.create_superuser(
            "report-manager", "manager@example.test", "Example-password-429!"
        )
        cls.outsider = get_user_model().objects.create_user("report-outsider")
        cls.year = AcademicYear.objects.create(
            name="1405", start_date=date(2026, 3, 21), end_date=date(2027, 3, 20)
        )
        cls.classroom = Classroom.objects.create(grade=7, section="A")
        cls.assessment = Assessment.objects.create(year=cls.year, name="Final")
        cls.publications = []
        for index in range(3):
            student = Student.objects.create(
                name=f"Student {index}",
                father_name="Father",
                last_name="Family",
                fees=0,
            )
            enrollment = Enrollment.objects.create(
                student=student, year=cls.year, classroom=cls.classroom
            )
            if index < 2:
                publication = ResultPublication.objects.create(
                    enrollment=enrollment,
                    assessment=cls.assessment,
                    version=1,
                    payload=sample_payload(admission=f"ST-REPORT-{index}"),
                    published_by=cls.manager,
                )
                cls.publications.append(publication)
        cls.filters = {
            "year": cls.year.pk,
            "assessment": cls.assessment.pk,
            "classroom": cls.classroom.pk,
        }

    def test_bulk_contains_only_published_students(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("school:bulk_report_pdf"), self.filters)
        self.assertEqual(response.status_code, 200)
        content = b"".join(response.streaming_content)
        response.close()
        document = PdfReader(io.BytesIO(content))
        self.assertEqual(len(document.pages), 2)
        text = "\n".join(page.extract_text() for page in document.pages)
        self.assertIn("ST-REPORT-0", text)
        self.assertIn("ST-REPORT-1", text)
        self.assertNotIn("ST-REPORT-2", text)

    def test_direct_pdf_requires_authorized_user(self):
        self.client.force_login(self.outsider)
        response = self.client.get(
            reverse("school:report_pdf", args=[self.publications[0].pk])
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse("school:bulk_report_pdf"), self.filters
            ).status_code,
            403,
        )

    def test_latest_publication_replaces_older_version_in_bulk(self):
        original = self.publications[0]
        ResultPublication.objects.filter(pk=original.pk).update(current=False)
        payload = sample_payload(admission="ST-CORRECTED")
        ResultPublication.objects.create(
            enrollment=original.enrollment,
            assessment=self.assessment,
            version=2,
            payload=payload,
            published_by=self.manager,
        )
        self.client.force_login(self.manager)
        response = self.client.get(reverse("school:bulk_report_pdf"), self.filters)
        text = "\n".join(
            page.extract_text()
            for page in PdfReader(
                io.BytesIO(b"".join(response.streaming_content))
            ).pages
        )
        response.close()
        self.assertIn("ST-CORRECTED", text)
        self.assertNotIn("ST-REPORT-0", text)

    def test_count_and_empty_state_are_visible(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("school:bulk_reports"), self.filters)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["count"], 2)
        empty = {**self.filters, "section": "B"}
        response = self.client.get(reverse("school:bulk_reports"), empty)
        self.assertEqual(response.context["count"], 0)
        self.assertEqual(
            self.client.get(reverse("school:bulk_report_pdf"), empty).status_code, 400
        )

    def test_backup_command_rejects_non_admin(self):
        with self.assertRaises(CommandError):
            call_command("backup_school", admin=self.outsider.username)


class BackupRestoreTests(SimpleTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.database = self.root / "school.sqlite3"
        self.media = self.root / "media"
        self.backups = self.root / "backups"
        self.media.mkdir()
        (self.media / "photo.jpg").write_bytes(b"original-photo")
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("CREATE TABLE django_migrations (app TEXT, name TEXT)")
            db.execute(
                "INSERT INTO django_migrations VALUES ('students', '0001_initial')"
            )
            db.execute("CREATE TABLE auth_user (id INTEGER PRIMARY KEY, username TEXT)")
            db.execute("INSERT INTO auth_user VALUES (1, 'original-admin')")
            db.commit()

    def test_roundtrip_restores_data_and_media_and_keeps_safety_backup(self):
        archive = create_backup(self.database, self.media, self.backups)
        manifest = validate_backup(archive)
        self.assertEqual(
            set(manifest["files"]), {"database.sqlite3", "media/photo.jpg"}
        )
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("UPDATE auth_user SET username='changed'")
            db.commit()
        (self.media / "photo.jpg").write_bytes(b"changed-photo")
        (self.media / "new.jpg").write_bytes(b"new")
        safety = restore_backup(archive, self.database, self.media, self.backups)
        self.assertTrue(safety.exists())
        self.assertNotEqual(safety, archive)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(
                db.execute("SELECT username FROM auth_user").fetchone()[0],
                "original-admin",
            )
        self.assertEqual((self.media / "photo.jpg").read_bytes(), b"original-photo")
        self.assertFalse((self.media / "new.jpg").exists())
        self.assertIn("media/new.jpg", validate_backup(safety)["files"])

    def _rewrite_archive(self, archive, changes):
        destination = self.root / "bad.zip"
        with zipfile.ZipFile(archive) as source, zipfile.ZipFile(
            destination, "w"
        ) as target:
            for info in source.infolist():
                target.writestr(
                    info.filename,
                    changes.get(info.filename, source.read(info.filename)),
                )
            for name in set(changes) - set(source.namelist()):
                target.writestr(name, changes[name])
        return destination

    def test_corrupt_archive_is_rejected_before_current_data_changes(self):
        archive = create_backup(self.database, self.media, self.backups)
        bad = self._rewrite_archive(archive, {"media/photo.jpg": b"tampered-photo"})
        before = hashlib.sha256(self.database.read_bytes()).hexdigest()
        with self.assertRaises(BackupError):
            restore_backup(bad, self.database, self.media, self.backups)
        self.assertEqual(before, hashlib.sha256(self.database.read_bytes()).hexdigest())
        self.assertEqual((self.media / "photo.jpg").read_bytes(), b"original-photo")

    def test_path_traversal_is_rejected(self):
        archive = create_backup(self.database, self.media, self.backups)
        bad = self._rewrite_archive(archive, {"media/../../escape.txt": b"attack"})
        with self.assertRaises(BackupError):
            validate_backup(bad)
        self.assertFalse((self.root / "escape.txt").exists())

    def test_public_backup_destination_is_rejected(self):
        with self.assertRaises(BackupError):
            create_backup(self.database, self.media, self.media / "backups")

    def test_active_sqlite_sidecar_blocks_restore(self):
        archive = create_backup(self.database, self.media, self.backups)
        Path(str(self.database) + "-wal").write_bytes(b"active")
        with self.assertRaises(BackupError):
            restore_backup(archive, self.database, self.media, self.backups)
