"""Render fictional annual reports for visual inspection; no database is used."""
import os
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'footsal.settings')
import django
django.setup()
from django.utils import timezone
from school.pdf import build_annual_report_pdf

parts = [{'key': key, 'label': label, 'mark': mark, 'maximum': cap} for key, label, mark, cap in (
    ('midyear', 'وسط سال', '16.00', '20.00'), ('annual', 'سالانه', '48.00', '60.00'),
    ('activity', 'فعالیت صنفی', '8.00', '10.00'), ('homework', 'کار خانگی', '9.00', '10.00'))]
subjects = ['دری', 'پشتو', 'ریاضی', 'ساینس', 'تعلیمات اسلامی', 'تاریخ', 'جغرافیه', 'کمپیوتر']
payload = {'report_type': 'annual', 'school': {'name': 'مکتب آزمایشی دانش', 'address': 'کابل، افغانستان', 'phone': '0700000000', 'print_details': '', 'logo_data': ''},
    'student': {'name': 'احمد', 'last_name': 'نمونه', 'father_name': 'محمد', 'admission_number': 'QA-ANNUAL-001'},
    'classroom': '7-A', 'year': '۱۴۰۵', 'assessment': 'سالانه',
    'rows': [{'subject': subject, 'components': parts, 'total': '81.00', 'maximum': '100', 'passed': True} for subject in subjects],
    'total': '648.00', 'maximum': '800', 'percentage': '81.00', 'passed': True,
    'attendance': {'present': 170, 'absent': 5, 'late': 2, 'excused': 3}, 'policy': {'version': 1}}
first = SimpleNamespace(pk=1, version=1, payload=payload, published_at=timezone.now())
many = deepcopy(payload)
many['student']['admission_number'] = 'QA-ANNUAL-002'
many['rows'] = many['rows'] * 8
many['total'] = '5184.00'
many['maximum'] = '6400'
second = SimpleNamespace(pk=2, version=1, payload=many, published_at=timezone.now())
output = root / 'output/pdf/annual-report-qa.pdf'
output.parent.mkdir(parents=True, exist_ok=True)
with build_annual_report_pdf([first, second]) as stream:
    output.write_bytes(stream.read())
print(output)
