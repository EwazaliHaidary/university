import datetime
import json
import pathlib
import sqlite3
import sys

root = pathlib.Path(__file__).resolve().parent.parent
folder = root / "backups"
folder.mkdir(exist_ok=True)
target = folder / (
    "before-school-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + ".sqlite3"
)
with sqlite3.connect(root / "db.sqlite3") as source, sqlite3.connect(target) as backup:
    source.backup(backup)
    print("Python:", sys.executable)
    print("Backup:", target)
    print("Integrity:", backup.execute("PRAGMA integrity_check").fetchone()[0])
    tables = [
        r[0]
        for r in source.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    counts = {
        name: source.execute('SELECT COUNT(*) FROM "' + name + '"').fetchone()[0]
        for name in tables
    }
    print(json.dumps(counts, indent=2))
    (folder / "original-counts.json").write_text(
        json.dumps(counts, indent=2), encoding="utf-8"
    )
    print(
        "Migrations:",
        source.execute("SELECT app,name FROM django_migrations").fetchall(),
    )
