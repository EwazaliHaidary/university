"""Published report cards with an embedded Dari font."""

from pathlib import Path
import base64
import io
from decimal import Decimal
from tempfile import SpooledTemporaryFile

import arabic_reshaper
import jdatetime
from bidi.algorithm import get_display
from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT = "SchoolDari"
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 42
INK = colors.HexColor("#153c45")
MUTED = colors.HexColor("#50636a")
LIGHT = colors.HexColor("#edf4f4")


def register_font():
    if FONT not in pdfmetrics.getRegisteredFontNames():
        font = Path(settings.BASE_DIR) / "static/fonts/NotoNaskhArabic-Regular.ttf"
        pdfmetrics.registerFont(TTFont(FONT, str(font)))


def rtl(value):
    return get_display(arabic_reshaper.reshape(str(value or "")))


def shamsi(value):
    if hasattr(value, "date"):
        value = (
            timezone.localtime(value).date()
            if timezone.is_aware(value)
            else value.date()
        )
    return jdatetime.date.fromgregorian(date=value).strftime("%Y-%m-%d")


def _lines(value, width, size=12):
    words = str(value or "").split()
    lines, line = [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if pdfmetrics.stringWidth(rtl(candidate), FONT, size) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = word
        while pdfmetrics.stringWidth(rtl(line), FONT, size) > width:
            end = max(1, len(line) - 1)
            while (
                end > 1 and pdfmetrics.stringWidth(rtl(line[:end]), FONT, size) > width
            ):
                end -= 1
            lines.append(line[:end])
            line = line[end:]
    if line:
        lines.append(line)
    return lines or [""]


def _right(pdf, value, x, y, size=12, color=INK):
    pdf.setFillColor(color)
    pdf.setFont(FONT, size)
    pdf.drawRightString(x, y, rtl(value))


def _center(pdf, value, x, y, size=12, color=INK):
    pdf.setFillColor(color)
    pdf.setFont(FONT, size)
    pdf.drawCentredString(x, y, rtl(value))


def _logo(pdf, logo, logo_data=''):
    if logo_data:
        try:
            pdf.drawImage(ImageReader(io.BytesIO(base64.b64decode(logo_data, validate=True))), MARGIN, PAGE_HEIGHT - 103, 58, 58, preserveAspectRatio=True, anchor='c', mask='auto')
        except (ValueError, OSError):
            pass
        return
    if not logo:
        return
    media_root = Path(settings.MEDIA_ROOT).resolve()
    path = (media_root / logo).resolve()
    if not path.is_relative_to(media_root) or not path.is_file():
        return
    try:
        pdf.drawImage(
            ImageReader(str(path)),
            MARGIN,
            PAGE_HEIGHT - 103,
            58,
            58,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )
    except (OSError, ValueError):
        return


def _header(pdf, publication, continuation=False):
    data = publication.payload
    school = data.get("school", {})
    student = data.get("student", {})
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(2)
    pdf.line(MARGIN, PAGE_HEIGHT - 35, PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 35)
    _logo(pdf, school.get("logo"), school.get('logo_data', ''))
    _center(pdf, school.get("name", "مکتب"), PAGE_WIDTH / 2 + 20, PAGE_HEIGHT - 69, 21)
    title = ('اطلاع‌نامهٔ نتایج سالانه' if data.get('report_type') == 'annual' else 'اطلاع‌نامهٔ نتایج امتحان') + (" - ادامه" if continuation else "")
    _center(pdf, title, PAGE_WIDTH / 2 + 20, PAGE_HEIGHT - 96, 15)
    contact = " - ".join(
        str(school.get(key, "")) for key in ("address", "phone") if school.get(key)
    )
    for index, line in enumerate(_lines(contact, PAGE_WIDTH - MARGIN * 2, 10)[:2]):
        _center(pdf, line, PAGE_WIDTH / 2, PAGE_HEIGHT - 119 - index * 15, 10, MUTED)
    y = PAGE_HEIGHT - 160
    name = " ".join(filter(None, (student.get("name"), student.get("last_name"))))
    items = [
        (f"نام شاگرد: {name}", f"نام پدر: {student.get('father_name', '')}"),
        (f"صنف: {data.get('classroom', '')}", f"سال تعلیمی: {data.get('year', '')}"),
        (f"امتحان: {data.get('assessment', '')}", "تاریخ نشر:"),
    ]
    for row_number, (right, left) in enumerate(items):
        right_lines = _lines(right, 244)
        left_lines = _lines(left, 244)
        for index, line in enumerate(right_lines):
            _right(pdf, line, PAGE_WIDTH - MARGIN, y - index * 18)
        for index, line in enumerate(left_lines):
            _right(pdf, line, PAGE_WIDTH / 2 - 8, y - index * 18)
        if row_number == 2:
            pdf.setFont("Helvetica", 11)
            pdf.setFillColor(INK)
            pdf.drawRightString(
                PAGE_WIDTH / 2 - 118, y, shamsi(publication.published_at)
            )
        y -= max(len(right_lines), len(left_lines)) * 18 + 5
    _right(pdf, "نمبر اساس:", PAGE_WIDTH - MARGIN, y)
    pdf.setFont("Helvetica", 11)
    pdf.setFillColor(INK)
    pdf.drawRightString(
        PAGE_WIDTH - MARGIN - 75, y, str(student.get("admission_number", ""))
    )
    version_label = f"نسخهٔ نشر: {publication.version}"
    if data.get('report_type') == 'annual':
        version_label += f" · قواعد: {data.get('policy', {}).get('version', '')}"
    _right(pdf, version_label, PAGE_WIDTH / 2 - 8, y)
    return y - 27


def _table_header(pdf, y):
    pdf.setFillColor(INK)
    pdf.rect(MARGIN, y - 28, PAGE_WIDTH - MARGIN * 2, 28, fill=1, stroke=0)
    columns = (
        ("نتیجه", 92),
        ("نمرهٔ کامل", 182),
        ("نمرهٔ اخذشده", 285),
        ("مضمون", 451),
    )
    for label, x in columns:
        _center(pdf, label, x, y - 19, 11, colors.white)
    return y - 28


def _footer(pdf, publication, page):
    pdf.setStrokeColor(colors.HexColor("#d4dfdf"))
    pdf.setLineWidth(0.5)
    pdf.line(MARGIN, 45, PAGE_WIDTH - MARGIN, 45)
    _right(
        pdf,
        f"نسخهٔ {publication.version} - صفحهٔ {page}",
        PAGE_WIDTH - MARGIN,
        28,
        9,
        MUTED,
    )
    pdf.setFont("Helvetica", 8)
    pdf.setFillColor(MUTED)
    pdf.drawString(
        MARGIN,
        28,
        f"Report {publication.pk} / {publication.payload.get('student', {}).get('admission_number', '')}",
    )


def _report(pdf, publication):
    page = 1
    y = _table_header(pdf, _header(pdf, publication))
    for index, row in enumerate(publication.payload.get("rows", [])):
        subject_lines = _lines(row.get("subject", ""), 193, 12)
        # Split unusually long subject names over continuation pages.
        offset = 0
        while offset < len(subject_lines):
            available_lines = max(0, int((y - 112) // 19) - 1)
            if available_lines < 1:
                _footer(pdf, publication, page)
                pdf.showPage()
                page += 1
                y = _table_header(pdf, _header(pdf, publication, True))
                continue
            part = subject_lines[offset : offset + available_lines]
            height = max(32, len(part) * 19 + 12)
            pdf.setFillColor(LIGHT if index % 2 == 0 else colors.white)
            pdf.rect(
                MARGIN, y - height, PAGE_WIDTH - MARGIN * 2, height, fill=1, stroke=0
            )
            for line_index, line in enumerate(part):
                _right(pdf, line, PAGE_WIDTH - MARGIN - 12, y - 21 - line_index * 19)
            if offset == 0:
                _center(pdf, row.get("marks", ""), 285, y - 22)
                _center(pdf, row.get("maximum", ""), 182, y - 22)
                _center(pdf, "کامیاب" if row.get("passed") else "ناکام", 92, y - 22)
            y -= height
            offset += len(part)
    if y < 255:
        _footer(pdf, publication, page)
        pdf.showPage()
        page += 1
        y = _header(pdf, publication, True)
    data = publication.payload
    y -= 30
    _right(
        pdf,
        f"مجموع نمرات: {data.get('total', '')} از {data.get('maximum', '')}",
        PAGE_WIDTH - MARGIN,
        y,
        13,
    )
    _right(pdf, f"فیصدی عمومی: {data.get('percentage', '')}", PAGE_WIDTH / 2 - 8, y, 13)
    y -= 30
    _right(
        pdf,
        "نتیجهٔ عمومی: " + ("کامیاب" if data.get("passed") else "ناکام"),
        PAGE_WIDTH - MARGIN,
        y,
        15,
    )
    if data.get("rank"):
        _right(pdf, f"درجه: {data['rank']}", PAGE_WIDTH / 2 - 8, y, 12)
    for line in _lines(
        data.get("school", {}).get("print_details", ""), PAGE_WIDTH - MARGIN * 2, 10
    ):
        if y < 175:
            _footer(pdf, publication, page)
            pdf.showPage()
            page += 1
            y = _header(pdf, publication, True)
        y -= 20
        _right(pdf, line, PAGE_WIDTH - MARGIN, y, 10, MUTED)
    y -= 65
    pdf.setStrokeColor(MUTED)
    for center, label in (
        (132, "امضای معلم صنف"),
        (298, "مهر مکتب"),
        (464, "امضای مدیریت"),
    ):
        pdf.line(center - 57, y, center + 57, y)
        _center(pdf, label, center, y - 23, 11)
    _footer(pdf, publication, page)
    pdf.showPage()


def build_report_pdf(publications, title="School report cards"):
    """The caller owns the returned stream; FileResponse closes it."""
    register_font()
    stream = SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode="w+b")
    try:
        pdf = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
        pdf.setTitle(title)
        pdf.setAuthor("School Management System")
        count = 0
        for publication in publications:
            _report(pdf, publication)
            count += 1
        if not count:
            raise ValueError("No published results selected.")
        pdf.save()
        stream.seek(0)
        return stream
    except Exception:
        stream.close()
        raise


def _annual_table_header(pdf, y):
    pdf.setFillColor(INK)
    pdf.rect(MARGIN, y - 28, PAGE_WIDTH - MARGIN * 2, 28, fill=1, stroke=0)
    for label, x in (('نتیجه', 67), ('مجموع', 120), ('خانگی', 174), ('صنفی', 230), ('سالانه', 286), ('وسط سال', 342), ('مضمون', 477)):
        _center(pdf, label, x, y - 19, 9, colors.white)
    return y - 28


def _annual_report(pdf, publication):
    page = 1
    y = _annual_table_header(pdf, _header(pdf, publication))
    for index, row in enumerate(publication.payload.get('rows', [])):
        subject_lines = _lines(row.get('subject', ''), 150, 10)
        offset = 0
        while offset < len(subject_lines):
            available = max(0, int((y - 112) // 17) - 1)
            if available < 1:
                _footer(pdf, publication, page)
                pdf.showPage()
                page += 1
                y = _annual_table_header(pdf, _header(pdf, publication, True))
                continue
            part = subject_lines[offset:offset + available]
            height = max(32, len(part) * 17 + 12)
            pdf.setFillColor(LIGHT if index % 2 == 0 else colors.white)
            pdf.rect(MARGIN, y - height, PAGE_WIDTH - MARGIN * 2, height, fill=1, stroke=0)
            for line_index, line in enumerate(part):
                _right(pdf, line, PAGE_WIDTH - MARGIN - 8, y - 21 - line_index * 17, 10)
            if offset == 0:
                values = {item['key']: item for item in row['components']}
                for key, x in (('midyear', 342), ('annual', 286), ('activity', 230), ('homework', 174)):
                    item = values[key]
                    mark = format(Decimal(str(item['mark'])).normalize(), 'f')
                    cap = format(Decimal(str(item['maximum'])).normalize(), 'f')
                    pdf.setFont('Helvetica', 8)
                    pdf.setFillColor(INK)
                    pdf.drawCentredString(x, y - 21, f'{mark}/{cap}')
                pdf.setFont('Helvetica', 9)
                pdf.drawCentredString(120, y - 21, format(Decimal(str(row['total'])).normalize(), 'f'))
                _center(pdf, 'کامیاب' if row['passed'] else 'ناکام', 67, y - 21, 9)
            y -= height
            offset += len(part)
    if y < 275:
        _footer(pdf, publication, page)
        pdf.showPage()
        page += 1
        y = _header(pdf, publication, True)
    data = publication.payload
    attendance = data['attendance']
    y -= 27
    _right(pdf, f"مجموع نمرات: {data['total']} از {data['maximum']}", PAGE_WIDTH - MARGIN, y, 12)
    _right(pdf, f"فیصدی عمومی: {data['percentage']}", PAGE_WIDTH / 2 - 8, y, 12)
    y -= 26
    _right(pdf, 'نتیجهٔ عمومی: ' + ('کامیاب' if data['passed'] else 'ناکام'), PAGE_WIDTH - MARGIN, y, 13)
    y -= 26
    _right(pdf, 'فیصدی گرد شده؛ کامیابی بر اساس مقدار دقیق است.', PAGE_WIDTH - MARGIN, y, 9, MUTED)
    y -= 22
    _right(pdf, f"حاضر: {attendance['present']}   غایب: {attendance['absent']}", PAGE_WIDTH - MARGIN, y, 11)
    _right(pdf, f"ناوقت: {attendance['late']}   رخصت: {attendance['excused']}", PAGE_WIDTH / 2 - 8, y, 11)
    for line in _lines(data.get('school', {}).get('print_details', ''), PAGE_WIDTH - MARGIN * 2, 10):
        if y < 160:
            _footer(pdf, publication, page)
            pdf.showPage()
            page += 1
            y = _header(pdf, publication, True)
        y -= 20
        _right(pdf, line, PAGE_WIDTH - MARGIN, y, 10, MUTED)
    y -= 58
    for center, label in ((132, 'امضای معلم صنف'), (298, 'مهر مکتب'), (464, 'امضای مدیریت')):
        pdf.line(center - 57, y, center + 57, y)
        _center(pdf, label, center, y - 23, 10)
    _footer(pdf, publication, page)
    pdf.showPage()


def build_annual_report_pdf(publications, title='Annual school report cards'):
    register_font()
    stream = SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode='w+b')
    try:
        pdf = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
        pdf.setTitle(title)
        pdf.setAuthor('School Management System')
        count = 0
        for publication in publications:
            _annual_report(pdf, publication)
            count += 1
        if not count:
            raise ValueError('No annual results selected.')
        pdf.save()
        stream.seek(0)
        return stream
    except Exception:
        stream.close()
        raise
