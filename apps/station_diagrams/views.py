"""Views for Ahmed Omar Hashem Station P&ID & Engineering Floor Layouts."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import render

from apps.accounts.i18n import get_request_language
from apps.hazid.models import HazidStudy
from apps.hazop.models import HazopStudy
from apps.observations.models import Activity
from apps.risk_assessment.models import RiskAssessment

from .catalog import (
    SHEETS_BY_SLUG,
    STATION_DOCS_DIR,
    STATION_PDF_PACKAGES,
    STATION_SHEETS,
    STATION_STATIC_DIR,
)


def _resolve_station_asset(filename: str):
    for root in (STATION_STATIC_DIR, STATION_DOCS_DIR):
        candidate = root / filename
        if candidate.is_file():
            return candidate
    return None


def _sheet_activity_queryset(user, sheet: dict):
    base_qs = Activity.objects.for_user(user)
    query = Q()
    for kw in sheet["keywords"]:
        query |= Q(work_location_text__icontains=kw) | Q(title__icontains=kw)
    return base_qs.filter(query).distinct()


@login_required
def station_pid_hub_view(request):
    lang = get_request_language(request)
    is_ar = lang == "ar"

    wing = (request.GET.get("wing") or "").strip().upper()
    filtered_sheets = [
        s for s in STATION_SHEETS if not wing or s["wing"] == wing
    ] or list(STATION_SHEETS)

    slug = (request.GET.get("sheet") or "").strip()
    active_sheet = SHEETS_BY_SLUG.get(slug)
    if active_sheet is None or (wing and active_sheet["wing"] != wing):
        active_sheet = filtered_sheets[0]

    base_activities = Activity.objects.for_user(request.user)
    sheet_cards = []
    for sheet in filtered_sheets:
        cnt = _sheet_activity_queryset(request.user, sheet).count()
        sheet_cards.append(
            {
                **sheet,
                "title": sheet["title_ar"] if is_ar else sheet["title_en"],
                "description": sheet["description_ar"] if is_ar else sheet["description_en"],
                "activity_count": cnt,
            }
        )

    active_localized = {
        **active_sheet,
        "title": active_sheet["title_ar"] if is_ar else active_sheet["title_en"],
        "description": active_sheet["description_ar"] if is_ar else active_sheet["description_en"],
    }
    sector_activities = _sheet_activity_queryset(request.user, active_sheet)[:20]

    context = {
        "wing_filter": wing,
        "sheets": sheet_cards,
        "active_sheet": active_localized,
        "sector_activities": sector_activities,
        "sector_activity_count": _sheet_activity_queryset(request.user, active_sheet).count(),
        "total_station_activities": base_activities.count(),
        "risk_count": RiskAssessment.objects.for_user(request.user).count(),
        "hazid_count": HazidStudy.objects.for_user(request.user).count(),
        "hazop_count": HazopStudy.objects.for_user(request.user).count(),
    }
    return render(request, "station_diagrams/hub.html", context)


@login_required
def station_sheet_image_view(request, slug: str):
    sheet = SHEETS_BY_SLUG.get(slug)
    if sheet is None:
        raise Http404("Station diagram sheet not found.")
    file_path = _resolve_station_asset(sheet["filename"])
    if file_path is None:
        raise Http404("Station diagram asset missing.")
    return FileResponse(open(file_path, "rb"), content_type="image/png")


@login_required
def station_sector_pdf_view(request, wing: str):
    pkg = STATION_PDF_PACKAGES.get((wing or "").strip().lower())
    if pkg is None:
        raise Http404("Station PDF package not found.")
    file_path = _resolve_station_asset(pkg["filename"])
    if file_path is None:
        raise Http404("Station PDF file missing.")
    resp = FileResponse(open(file_path, "rb"), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="{pkg["filename"]}"'
    return resp
