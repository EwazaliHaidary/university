import re

from django import forms
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .models import AcademicYear, Assessment, Classroom, Enrollment, ResultPublication, AnnualPublication
from .pdf import build_report_pdf, build_annual_report_pdf, shamsi
from .permissions import can_view_report


class ReportFilterForm(forms.Form):
    year = forms.ModelChoiceField(
        label="سال تعلیمی", queryset=AcademicYear.objects.all()
    )
    assessment = forms.ModelChoiceField(
        label="امتحان", queryset=Assessment.objects.filter(annual_component__isnull=True).select_related("year")
    )
    classroom = forms.ModelChoiceField(
        label="صنف", queryset=Classroom.objects.all(), required=False
    )
    section = forms.CharField(label="شعبه", required=False, max_length=20)

    def clean(self):
        data = super().clean()
        year, assessment = data.get("year"), data.get("assessment")
        if year and assessment and assessment.year_id != year.pk:
            self.add_error(
                "assessment", "امتحان باید مربوط سال تعلیمی انتخاب‌شده باشد."
            )
        return data


def _published_results(filters):
    queryset = ResultPublication.objects.filter(
        current=True, enrollment__year=filters["year"], assessment=filters["assessment"]
    )
    if filters.get("classroom"):
        queryset = queryset.filter(enrollment__classroom=filters["classroom"])
    if filters.get("section"):
        queryset = queryset.filter(enrollment__classroom__section=filters["section"])
    return queryset.order_by(
        "enrollment__classroom__grade",
        "enrollment__classroom__section",
        "enrollment__student__name",
        "pk",
    )


def _publication(request, pk):
    publication = get_object_or_404(
        ResultPublication.objects.select_related(
            "enrollment__student",
            "enrollment__classroom",
            "enrollment__year",
            "assessment",
        ),
        pk=pk,
    )
    if not can_view_report(request.user, publication):
        raise PermissionDenied
    if not publication.current and not request.user.has_perm("school.publish_results"):
        raise PermissionDenied
    return publication


def _safe_name(value):
    return (
        re.sub(r"[^\w.-]+", "-", str(value), flags=re.UNICODE).strip("-")[:60]
        or "report"
    )


@login_required
def report_card(request, pk):
    publication = _publication(request, pk)
    return render(
        request,
        "school/report_card.html",
        {
            "publication": publication,
            "report": publication.payload,
            "report_date": shamsi(publication.published_at),
        },
    )


@login_required
def report_pdf(request, pk):
    publication = _publication(request, pk)
    data = publication.payload
    filename = "report-{}-{}-{}-v{}.pdf".format(
        _safe_name(data.get("student", {}).get("admission_number", pk)),
        _safe_name(data.get("year", "year")),
        _safe_name(data.get("assessment", "exam")),
        publication.version,
    )
    stream = build_report_pdf([publication], title=filename[:-4])
    response = FileResponse(
        stream,
        content_type="application/pdf",
        filename=filename,
        as_attachment=request.GET.get("download") == "1",
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@permission_required("school.publish_results", raise_exception=True)
def bulk_reports(request):
    form = ReportFilterForm(request.GET or None)
    results, count = ResultPublication.objects.none(), None
    if form.is_bound and form.is_valid():
        results = _published_results(form.cleaned_data)
        count = results.count()
    return render(
        request,
        "school/bulk_reports.html",
        {
            "form": form,
            "count": count,
            "results": results.only("id", "version", "payload", "published_at")[:100],
            "pdf_url": reverse("school:bulk_report_pdf")
            + "?"
            + request.GET.urlencode(),
        },
    )


@login_required
@permission_required("school.publish_results", raise_exception=True)
def bulk_report_pdf(request):
    form = ReportFilterForm(request.GET)
    if not form.is_valid():
        return render(request, "school/bulk_reports.html", {"form": form}, status=400)
    results = _published_results(form.cleaned_data).only(
        "id", "version", "payload", "published_at"
    )
    if not results.exists():
        return HttpResponseBadRequest("برای این فیلترها اطلاع‌نامهٔ نشرشده موجود نیست.")
    filename = "reports-{}-{}.pdf".format(
        _safe_name(form.cleaned_data["year"].name),
        _safe_name(form.cleaned_data["assessment"].name),
    )
    stream = build_report_pdf(results.iterator(chunk_size=100), title=filename[:-4])
    response = FileResponse(
        stream,
        content_type="application/pdf",
        filename=filename,
        as_attachment=request.GET.get("download") == "1",
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@permission_required("school.publish_results", raise_exception=True)
def report_history(request, pk):
    enrollment = get_object_or_404(
        Enrollment.objects.select_related("student", "classroom", "year"), pk=pk
    )
    publications = (
        ResultPublication.objects.filter(enrollment=enrollment)
        .select_related("assessment", "published_by")
        .order_by("-published_at", "-version")
    )
    return render(
        request,
        "school/report_history.html",
        {"enrollment": enrollment, "publications": publications, 'annual_publications': AnnualPublication.objects.filter(enrollment=enrollment).order_by('-version')},
    )


class AnnualReportFilterForm(forms.Form):
    year = forms.ModelChoiceField(label='سال تعلیمی', queryset=AcademicYear.objects.all())
    classroom = forms.ModelChoiceField(label='صنف و شعبه', queryset=Classroom.objects.all())
    section = forms.CharField(label='شعبه (اختیاری)', required=False, max_length=20)


def _annual_publication(request, pk):
    publication = get_object_or_404(AnnualPublication.objects.select_related('enrollment__student', 'enrollment__classroom', 'enrollment__year'), pk=pk)
    if not can_view_report(request.user, publication):
        raise PermissionDenied
    if not publication.current and not request.user.has_perm('school.publish_results'):
        raise PermissionDenied
    return publication


def _annual_results(data):
    results = AnnualPublication.objects.filter(current=True, enrollment__year=data['year'], enrollment__classroom=data['classroom'])
    if data.get('section'):
        results = results.filter(enrollment__classroom__section=data['section'])
    return results.order_by('enrollment__student__name', 'pk')


@login_required
def annual_report_card(request, pk):
    publication = _annual_publication(request, pk)
    response = render(request, 'school/annual_report.html', {'publication': publication, 'report': publication.payload, 'report_date': shamsi(publication.published_at)})
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
def annual_report_pdf(request, pk):
    publication = _annual_publication(request, pk)
    filename = f'annual-{_safe_name(publication.payload.get("student", {}).get("admission_number", pk))}-v{publication.version}.pdf'
    response = FileResponse(build_annual_report_pdf([publication]), content_type='application/pdf', filename=filename, as_attachment=request.GET.get('download') == '1')
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@permission_required('school.publish_results', raise_exception=True)
def annual_bulk_reports(request):
    form = AnnualReportFilterForm(request.GET or None)
    results, count = AnnualPublication.objects.none(), None
    if form.is_bound and form.is_valid():
        results = _annual_results(form.cleaned_data)
        count = results.count()
    response = render(request, 'school/annual_bulk_reports.html', {'form': form, 'results': results[:100], 'count': count,
        'pdf_url': reverse('school:annual_bulk_report_pdf') + '?' + request.GET.urlencode()})
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@permission_required('school.publish_results', raise_exception=True)
def annual_bulk_report_pdf(request):
    form = AnnualReportFilterForm(request.GET)
    if not form.is_valid():
        return render(request, 'school/annual_bulk_reports.html', {'form': form}, status=400)
    results = _annual_results(form.cleaned_data)
    if not results.exists():
        return HttpResponseBadRequest('اطلاع‌نامهٔ سالانه برای این صنف موجود نیست.')
    response = FileResponse(build_annual_report_pdf(results.iterator(chunk_size=100)), content_type='application/pdf', filename='annual-reports.pdf', as_attachment=request.GET.get('download') == '1')
    response['Cache-Control'] = 'private, no-store'
    return response
