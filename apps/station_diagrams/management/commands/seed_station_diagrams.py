"""Idempotently seed Ahmed Omar Hashem Station P&ID & engineering floor diagrams."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.station_diagrams.catalog import STATION_SHEETS
from apps.station_diagrams.models import StationDiagram


class Command(BaseCommand):
    help = "Idempotently seed StationDiagram metadata records for Ahmed Omar Hashem Station."

    def handle(self, *args, **options):
        created = 0
        updated = 0
        for sheet in STATION_SHEETS:
            _, was_created = StationDiagram.objects.update_or_create(
                code=sheet["code"],
                defaults={
                    "slug": sheet["slug"],
                    "drawing_number": sheet["code"],
                    "revision": sheet.get("revision", "01"),
                    "wing": sheet["wing"],
                    "floor": sheet["floor"],
                    "title_en": sheet["title_en"],
                    "title_ar": sheet["title_ar"],
                    "description_en": sheet["description_en"],
                    "description_ar": sheet["description_ar"],
                    "pdf_filename": sheet["pdf_filename"],
                    "pdf_page_number": sheet["pdf_page_number"],
                    "image_filename": sheet["filename"],
                    "location_tag": sheet["location_tag"],
                    "keywords": sheet["keywords"],
                    "equipment_tags": sheet.get("equipment_tags", []),
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"StationDiagram seed complete: {created} created, {updated} updated."
            )
        )
