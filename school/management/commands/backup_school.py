from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from school.backup import BackupError, create_backup, validate_backup


def require_admin(username):
    if (
        not get_user_model()
        .objects.filter(username=username, is_active=True, is_superuser=True)
        .exists()
    ):
        raise CommandError(
            "--admin must name an active superuser. Run only from the administrator's operating-system account."
        )


class Command(BaseCommand):
    help = "Create or verify an administrator-only SQLite/media backup."

    def add_arguments(self, parser):
        parser.add_argument("--admin", required=True)
        parser.add_argument("--verify", type=Path)

    def handle(self, *args, **options):
        require_admin(options["admin"])
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("This command supports SQLite only.")
        try:
            if options["verify"]:
                manifest = validate_backup(options["verify"])
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Verified {len(manifest['files'])} files and database integrity."
                    )
                )
            else:
                path = create_backup(
                    settings.DATABASES["default"]["NAME"],
                    settings.MEDIA_ROOT,
                    settings.SCHOOL_BACKUP_ROOT,
                )
                self.stdout.write(self.style.SUCCESS(str(path)))
        except BackupError as error:
            raise CommandError(str(error)) from error
