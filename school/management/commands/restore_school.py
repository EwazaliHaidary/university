from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.migrations.loader import MigrationLoader

from school.backup import BackupError, restore_backup, validate_backup
from school.management.commands.backup_school import require_admin


class Command(BaseCommand):
    help = "Restore a verified SQLite/media backup while the application is stopped."

    def add_arguments(self, parser):
        parser.add_argument("archive", type=Path)
        parser.add_argument("--admin", required=True)
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--offline", action="store_true")

    def handle(self, *args, **options):
        require_admin(options["admin"])
        if not options["confirm"] or not options["offline"]:
            raise CommandError(
                "Stop the web server and workers, then pass both --offline and --confirm."
            )
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("This command supports SQLite only.")
        try:
            manifest = validate_backup(options["archive"])
            available = set(MigrationLoader(None).disk_migrations)
            if set(map(tuple, manifest["migrations"])) - available:
                raise BackupError(
                    "Backup contains migrations unavailable in this checkout."
                )
            connections.close_all()
            safety = restore_backup(
                options["archive"],
                settings.DATABASES["default"]["NAME"],
                settings.MEDIA_ROOT,
                settings.SCHOOL_BACKUP_ROOT,
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"Restored. Safety backup: {safety}. Run migrate and check before starting the server."
                )
            )
        except BackupError as error:
            raise CommandError(str(error)) from error
