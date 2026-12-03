"""Copy a supplied SQLite DB read-only and test migration only on the copy."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
QUERIES = (
    "select id, student_id, fees, total_fee, month, year, pay_date from Finance_fee order by id",
    "select id, student_fee_id, amount, payment_date from Finance_paingfee order by id",
    "select id, teacher_id, employee_id, amount, month, year, pay_date from Finance_teachersalaries order by id",
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: python scripts/check_existing_copy.py path/to/source.sqlite3"
        )
    source = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="school-copy-check-") as directory:
        copy = Path(directory) / "copy.sqlite3"
        with closing(
            sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        ) as src, closing(sqlite3.connect(copy)) as dst:
            src.backup(dst)
        with closing(sqlite3.connect(copy)) as db:
            if db.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Source copy fails SQLite integrity check")
            foreign_keys_before = db.execute("pragma foreign_key_check").fetchall()
            before = [db.execute(query).fetchall() for query in QUERIES]
        env = os.environ.copy()
        env.update(
            DJANGO_DATABASE_ENGINE="sqlite",
            DJANGO_DATABASE_PATH=str(copy),
            DJANGO_SECRET_KEY="fictional-isolated-migration-test-key-123456",
            DJANGO_DEBUG="true",
        )
        subprocess.run(
            [sys.executable, "manage.py", "migrate", "--noinput"],
            cwd=ROOT,
            env=env,
            check=True,
        )
        with closing(sqlite3.connect(copy)) as db:
            after = [db.execute(query).fetchall() for query in QUERIES]
            foreign_keys_after = db.execute("pragma foreign_key_check").fetchall()
        if before != after or foreign_keys_before != foreign_keys_after:
            raise RuntimeError(
                "Financial records or foreign-key consistency changed during migration"
            )
        print(
            "Read-only source copied; isolated migration preserved financial identities, amounts, dates and foreign-key consistency."
        )
        print("Pre-existing foreign-key issues:", len(foreign_keys_before))


if __name__ == "__main__":
    main()
