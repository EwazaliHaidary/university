import argparse
import json
import pathlib
import sqlite3

parser = argparse.ArgumentParser()
parser.add_argument("database", type=pathlib.Path)
args = parser.parse_args()
root = pathlib.Path(__file__).resolve().parent.parent
expected = json.loads(
    (root / "backups" / "original-counts.json").read_text(encoding="utf-8")
)

with sqlite3.connect(args.database) as database:
    assert database.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert database.execute("PRAGMA foreign_key_check").fetchall() == []
    tables = {
        row[0]
        for row in database.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    for table, count in expected.items():
        if table == "django_migrations":
            continue
        assert table in tables, f"missing table: {table}"
        current = database.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        assert current >= count, f"{table}: expected at least {count}, found {current}"
    student_count, admission_count = database.execute(
        "SELECT COUNT(*), COUNT(DISTINCT admission_number) FROM students_student WHERE admission_number IS NOT NULL"
    ).fetchone()
    assert student_count == expected["students_student"] == admission_count
    legacy_overpayment = database.execute(
        "SELECT SUM(amount) FROM Finance_paingfee WHERE student_fee_id=1"
    ).fetchone()[0]
    assert legacy_overpayment == 3000
print("Migration data verification: OK")
