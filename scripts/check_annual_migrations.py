"""Verify fresh migrations and a fictional legacy grade/publication on a temporary database."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix='annual-migration-check-') as directory:
        database = Path(directory) / 'fictional.sqlite3'
        env = os.environ.copy()
        env.update(DJANGO_SECRET_KEY='fictional-migration-secret-123456789', DJANGO_DATABASE_ENGINE='sqlite',
                   DJANGO_DATABASE_PATH=str(database), DJANGO_DEBUG='true')
        def run(*args):
            print('RUN manage.py', *args, flush=True)
            subprocess.run([sys.executable, 'manage.py', *args], cwd=ROOT, env=env, check=True)
        run('migrate', '--noinput')
        fixture = ("from datetime import date; from django.contrib.auth import get_user_model; "
            "from students.models import Student; from school.models import AcademicYear,Classroom,Subject,Course,Assessment,Enrollment,Grade,ResultPublication; "
            "u=get_user_model().objects.create_user('fictional-migration-user'); "
            "y=AcademicYear.objects.create(name='fictional-year',start_date=date(2026,3,21),end_date=date(2027,3,20)); "
            "c=Classroom.objects.create(grade=7,section='A'); s=Subject.objects.create(name='fictional',code='QA'); "
            "course=Course.objects.create(year=y,classroom=c,subject=s); exam=Assessment.objects.create(year=y,name='legacy exam'); "
            "st=Student.objects.create(name='fictional',last_name='student',father_name='parent',fees=1000); "
            "enrollment=Enrollment.objects.create(student=st,year=y,classroom=c); "
            "g=Grade(enrollment=enrollment,course=course,assessment=exam,marks=81,updated_by=u); g._authorized_write=True; g.save(); "
            "ResultPublication.objects.create(enrollment=enrollment,assessment=exam,version=1,payload={'fixture':'legacy'},published_by=u)")
        run('shell', '-c', fixture)
        def snapshot():
            with closing(sqlite3.connect(database)) as db:
                return (db.execute('select id,enrollment_id,course_id,assessment_id,marks from school_grade').fetchall(),
                        db.execute('select id,enrollment_id,assessment_id,version,payload from school_resultpublication').fetchall())
        before = snapshot()
        run('migrate', 'school', '0001', '--noinput')
        run('migrate', '--noinput')
        assert before == snapshot(), 'Legacy grades or publications changed.'
        run('check')
        run('makemigrations', '--check', '--dry-run')
        print('Fictional legacy grades and publication preserved.')


if __name__ == '__main__':
    main()
