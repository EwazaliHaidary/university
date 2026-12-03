"""Exercise fresh/legacy migrations and checks using only fictional temporary data."""

import os
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def run(env, *args):
    print("RUN manage.py", *args, flush=True)
    subprocess.run([sys.executable, "manage.py", *args], cwd=ROOT, env=env, check=True)


def main():
    with tempfile.TemporaryDirectory(prefix="school-release-check-") as directory:
        env = os.environ.copy()
        env.update(
            DJANGO_SECRET_KEY="fictional-long-test-key-1234567890-abcdefghij-1234567890",
            DJANGO_DATABASE_ENGINE="sqlite",
            DJANGO_DATABASE_PATH=str(Path(directory) / "test.sqlite3"),
            DJANGO_DEBUG="true",
            DJANGO_SSL_REDIRECT="false",
        )
        run(env, "migrate", "--noinput")
        run(env, "check")
        run(env, "makemigrations", "--check", "--dry-run")
        fixture = (
            "from students.models import Student; from Finance.models import fee,paingFee; "
            "s=Student.objects.create(name='Fictional',last_name='Student',father_name='Parent',fees=1000); "
            "f=fee.objects.create(student=s,fees=1000,total_fee=1000,month='حمل',year=1405); "
            "paingFee.objects.create(student_fee=f,amount=400)"
        )
        run(env, "shell", "-c", fixture)
        with closing(sqlite3.connect(env["DJANGO_DATABASE_PATH"])) as db:
            before = db.execute(
                "select id, student_id, total_fee, month, year, pay_date from Finance_fee"
            ).fetchone()
            payment_before = db.execute(
                "select id, student_fee_id, amount, payment_date from Finance_paingfee"
            ).fetchone()
        run(env, "migrate", "Finance", "0007", "--noinput")
        run(env, "migrate", "--noinput")
        with closing(sqlite3.connect(env["DJANGO_DATABASE_PATH"])) as db:
            after = db.execute(
                "select id, student_id, total_fee, month, year, pay_date from Finance_fee"
            ).fetchone()
            payment_after = db.execute(
                "select id, student_fee_id, amount, payment_date from Finance_paingfee"
            ).fetchone()
            flagged = db.execute(
                "select period_needs_review from Finance_fee"
            ).fetchone()[0]
            unknown = db.execute(
                "select snapshot_base, snapshot_total, snapshot_remaining from Finance_paingfee"
            ).fetchone()
        assert (
            before == after
            and payment_before == payment_after
            and flagged == 1
            and unknown == (None, None, None)
        )
        print(
            "Fictional legacy migration preserved dates, links and amounts; period flagged; snapshots unknown."
        )


if __name__ == "__main__":
    main()
