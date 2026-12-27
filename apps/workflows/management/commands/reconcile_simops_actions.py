"""Idempotent command to link existing SIMOPS corrective actions to SimopsRecord via FK.

Never guesses based on titles — links ONLY when source_module == 'SIMOPS' and
source_record_id is an exact UUID match to an existing SimopsRecord.
"""

from __future__ import annotations

import uuid

from django.core.management.base import BaseCommand

from apps.simops.models import SimopsRecord
from apps.workflows.models import CorrectiveActionItem, WorkflowModule


class Command(BaseCommand):
    help = "Safely backfill CorrectiveActionItem.simops_record from exact SIMOPS UUID references."

    def handle(self, *args, **options):
        linked = 0
        unmatched = 0
        qs = CorrectiveActionItem.objects.filter(
            source_module=WorkflowModule.SIMOPS,
            simops_record__isnull=True,
        )
        for item in qs:
            raw_id = (item.source_record_id or "").strip()
            try:
                parsed = uuid.UUID(raw_id)
            except (ValueError, TypeError):
                unmatched += 1
                continue
            simops = SimopsRecord.objects.filter(pk=parsed).first()
            if simops:
                item.simops_record = simops
                item.save(update_fields=["simops_record", "updated_at"])
                linked += 1
            else:
                unmatched += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Reconciliation complete: {linked} linked, {unmatched} kept unlinked for manual review."
            )
        )
