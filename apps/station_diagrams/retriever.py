"""Retrieve matching Ahmed Omar Hashem Station P&ID context for field-photo AI analysis."""

from __future__ import annotations

from django.urls import reverse

from apps.station_diagrams.models import StationDiagram


def retrieve_matching_station_diagram(
    work_location_text: str = "",
    title: str = "",
    description: str = "",
) -> dict | None:
    """Match an activity's location/text against stored StationDiagram P&ID records."""
    haystack = f"{work_location_text} {title} {description}".lower().strip()
    if not haystack:
        return None

    best_score = 0
    best_obj: StationDiagram | None = None

    for diag in StationDiagram.objects.all():
        score = 0
        if diag.location_tag and diag.location_tag.lower() in haystack:
            score += 10
        if diag.code and diag.code.lower() in haystack:
            score += 10
        for kw in diag.keywords or []:
            if kw and kw.lower() in haystack:
                score += 4
        if diag.wing.lower() in haystack and diag.floor.lower() in haystack:
            score += 5
        if score > best_score:
            best_score = score
            best_obj = diag

    if best_obj is None or best_score <= 0:
        return None

    wing_key = best_obj.wing.lower()
    pdf_url = reverse("station_diagrams:sector_pdf", args=[wing_key]) + f"#page={best_obj.pdf_page_number}"
    sheet_url = reverse("station_diagrams:sheet_image", args=[best_obj.slug])
    hub_url = reverse("station_diagrams:hub") + f"?wing={best_obj.wing}&sheet={best_obj.slug}"

    return {
        "code": best_obj.code,
        "slug": best_obj.slug,
        "drawing_number": best_obj.drawing_number,
        "revision": best_obj.revision,
        "wing": best_obj.wing,
        "floor": best_obj.floor,
        "title_en": best_obj.title_en,
        "title_ar": best_obj.title_ar,
        "description_en": best_obj.description_en,
        "description_ar": best_obj.description_ar,
        "pdf_filename": best_obj.pdf_filename,
        "pdf_page_number": best_obj.pdf_page_number,
        "image_filename": best_obj.image_filename,
        "equipment_tags": best_obj.equipment_tags or [],
        "pdf_url": pdf_url,
        "sheet_url": sheet_url,
        "hub_url": hub_url,
    }
