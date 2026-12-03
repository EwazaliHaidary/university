"""SQLite and media backups with validated, staged restoration."""

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

FORMAT_VERSION = 1
MAX_TOTAL_SIZE = 5 * 1024 * 1024 * 1024
MAX_FILE_SIZE = 1024 * 1024 * 1024
MAX_FILES = 100000


class BackupError(ValueError):
    pass


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _check_database(path):
    try:
        with closing(
            sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        ) as database:
            if database.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("Database integrity check failed.")
            if database.execute("PRAGMA foreign_key_check").fetchone():
                raise BackupError("Database contains broken foreign keys.")
            tables = {
                row[0]
                for row in database.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if not {"django_migrations", "auth_user"}.issubset(tables):
                raise BackupError("This is not a school Django database.")
            return [
                list(row)
                for row in database.execute(
                    "SELECT app, name FROM django_migrations ORDER BY app, name"
                )
            ]
    except sqlite3.Error as error:
        raise BackupError("Unreadable SQLite database.") from error


def _paths(database_path, media_root, backup_root):
    database = Path(database_path).resolve()
    media = Path(media_root).resolve()
    backups = Path(backup_root).resolve()
    if database.is_relative_to(media) or backups.is_relative_to(media):
        raise BackupError(
            "Database and backups must be outside the public media directory."
        )
    if media == media.parent or database == database.parent:
        raise BackupError("Unsafe restore destination.")
    return database, media, backups


def create_backup(database_path, media_root, backup_root):
    database, media, backups = _paths(database_path, media_root, backup_root)
    if not database.is_file():
        raise BackupError("SQLite database does not exist.")
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = backups / f"school-backup-{stamp}.zip"
    temporary = backups / (destination.name + ".partial")
    try:
        with tempfile.TemporaryDirectory(prefix="school-backup-") as scratch:
            snapshot = Path(scratch) / "database.sqlite3"
            with closing(sqlite3.connect(database)) as source, closing(
                sqlite3.connect(snapshot)
            ) as target:
                source.backup(target)
            migrations = _check_database(snapshot)
            manifest = {
                "format": FORMAT_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "database_engine": "sqlite3",
                "migrations": migrations,
                "files": {},
            }
            paths = [(snapshot, "database.sqlite3")]
            if media.exists():
                for path in sorted(media.rglob("*")):
                    if path.is_symlink():
                        raise BackupError(
                            "Symbolic links are not supported in media backups."
                        )
                    if path.is_file():
                        paths.append(
                            (path, "media/" + path.relative_to(media).as_posix())
                        )
            if len(paths) > MAX_FILES:
                raise BackupError("Backup has too many files.")
            total_size = 0
            with zipfile.ZipFile(
                temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
            ) as archive:
                for path, name in paths:
                    before = path.stat()
                    total_size += before.st_size
                    if before.st_size > MAX_FILE_SIZE or total_size > MAX_TOTAL_SIZE:
                        raise BackupError("Backup exceeds the configured size limit.")
                    digest = _hash(path)
                    archive.write(path, name)
                    after = path.stat()
                    if (before.st_size, before.st_mtime_ns) != (
                        after.st_size,
                        after.st_mtime_ns,
                    ):
                        raise BackupError(
                            "A media file changed during backup; pause writes and retry."
                        )
                    manifest["files"][name] = {"size": after.st_size, "sha256": digest}
                archive.writestr(
                    "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
                )
            validate_backup(temporary)
            os.replace(temporary, destination)
        return destination
    finally:
        if temporary.exists():
            temporary.unlink()


def _safe_member(info):
    path = PurePosixPath(info.filename)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in info.filename
        or ":" in info.filename
        or not path.parts
        or str(path) != info.filename
    ):
        raise BackupError("Archive contains an unsafe path.")
    if stat.S_ISLNK(info.external_attr >> 16) or info.is_dir():
        raise BackupError("Archive contains unsupported entries.")
    if info.filename not in {
        "manifest.json",
        "database.sqlite3",
    } and not info.filename.startswith("media/"):
        raise BackupError("Archive contains an unexpected file.")
    if info.file_size > MAX_FILE_SIZE:
        raise BackupError("Archive file exceeds the size limit.")


def validate_backup(archive_path, extract_to=None):
    """Validate all members before returning trusted manifest metadata."""
    try:
        with zipfile.ZipFile(archive_path) as archive:
            entries = archive.infolist()
            names = [item.filename for item in entries]
            if len(entries) > MAX_FILES + 1 or len(names) != len(set(names)):
                raise BackupError("Archive has excessive or duplicate entries.")
            if sum(item.file_size for item in entries) > MAX_TOTAL_SIZE:
                raise BackupError("Archive exceeds the total size limit.")
            for item in entries:
                _safe_member(item)
            if "manifest.json" not in names or "database.sqlite3" not in names:
                raise BackupError("Backup manifest or database is missing.")
            if archive.getinfo("manifest.json").file_size > 16 * 1024 * 1024:
                raise BackupError("Manifest is too large.")
            manifest = json.loads(archive.read("manifest.json"))
            if (
                manifest.get("format") != FORMAT_VERSION
                or manifest.get("database_engine") != "sqlite3"
            ):
                raise BackupError("Unsupported backup format.")
            members = manifest.get("files", {})
            if set(members) != set(names) - {"manifest.json"}:
                raise BackupError("Manifest does not match archive contents.")
            with tempfile.TemporaryDirectory(prefix="school-validate-") as scratch:
                destination = Path(extract_to) if extract_to else Path(scratch)
                destination.mkdir(parents=True, exist_ok=True)
                for item in entries:
                    if item.filename == "manifest.json":
                        continue
                    expected = members[item.filename]
                    if item.file_size != expected.get("size"):
                        raise BackupError("Backup size verification failed.")
                    output = destination.joinpath(*PurePosixPath(item.filename).parts)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    digest = hashlib.sha256()
                    with archive.open(item) as source, output.open("wb") as target:
                        for block in iter(lambda: source.read(1024 * 1024), b""):
                            digest.update(block)
                            target.write(block)
                    if digest.hexdigest() != expected.get("sha256"):
                        raise BackupError("Backup checksum verification failed.")
                migrations = _check_database(destination / "database.sqlite3")
                if migrations != manifest.get("migrations"):
                    raise BackupError("Migration manifest does not match the database.")
            return manifest
    except (
        zipfile.BadZipFile,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        OSError,
    ) as error:
        raise BackupError("Backup archive is invalid or unreadable.") from error


def restore_backup(archive_path, database_path, media_root, backup_root):
    """Run offline after closing Django connections; preserve a safety backup."""
    database, media, backups = _paths(database_path, media_root, backup_root)
    database.parent.mkdir(parents=True, exist_ok=True)
    media.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(database) + suffix).exists():
            raise BackupError(
                "SQLite sidecar exists. Stop all writers and checkpoint before restoring."
            )
    validate_backup(archive_path)
    safety = create_backup(database, media, backups) if database.exists() else None
    with tempfile.TemporaryDirectory(
        prefix="school-restore-", dir=database.parent
    ) as scratch:
        staging = Path(scratch)
        validate_backup(archive_path, extract_to=staging)
        staged_media = staging / "media"
        staged_media.mkdir(exist_ok=True)
        old_database = staging / "previous.sqlite3"
        # Media staging shares its destination filesystem.
        media_stage = Path(tempfile.mkdtemp(prefix=".school-media-", dir=media.parent))
        media_previous = media_stage / "previous"
        media_replacement = media_stage / "replacement"
        shutil.copytree(staged_media, media_replacement)
        database_moved = media_moved = installed_database = installed_media = False
        try:
            if database.exists():
                os.replace(database, old_database)
                database_moved = True
            if media.exists():
                os.replace(media, media_previous)
                media_moved = True
            os.replace(staging / "database.sqlite3", database)
            installed_database = True
            os.replace(media_replacement, media)
            installed_media = True
            _check_database(database)
        except Exception:
            if installed_database:
                database.unlink()
            if installed_media:
                os.replace(media, media_replacement)
            if database_moved:
                os.replace(old_database, database)
            if media_moved:
                os.replace(media_previous, media)
            raise
        finally:
            shutil.rmtree(media_stage)
    return safety
