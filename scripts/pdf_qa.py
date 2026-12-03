"""Generate synthetic report cards for rendered PDF inspection."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "footsal.settings")

import django

django.setup()

from django.utils import timezone
from school.pdf import build_report_pdf
from school.tests_pdf_backup import sample_payload

output = root / "output/pdf"
output.mkdir(parents=True, exist_ok=True)
records = []
for number, count in ((1, 12), (2, 75), (3, 8)):
    payload = sample_payload(
        admission=f"QA-ST-{number:03}",
        name="احمد" if number != 2 else "فاطمه",
        subject_count=count,
    )
    subjects = [
        "دری",
        "پشتو",
        "تعلیمات اسلامی",
        "ریاضی",
        "ساینس",
        "علوم اجتماعی",
        "تاریخ",
        "جغرافیه",
        "انگلیسی",
        "کمپیوتر",
        "هنر",
        "تربیت بدنی",
    ]
    for index, row in enumerate(payload["rows"]):
        row["subject"] = subjects[index % len(subjects)]
    records.append(
        SimpleNamespace(
            pk=number, version=number, payload=payload, published_at=timezone.now()
        )
    )
with build_report_pdf(records) as stream:
    (output / "report-cards-qa.pdf").write_bytes(stream.read())
print(output / "report-cards-qa.pdf")
