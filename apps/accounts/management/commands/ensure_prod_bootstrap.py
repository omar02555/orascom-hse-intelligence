"""Idempotent environment-driven initial HSE Manager bootstrap command for first installation.

NEVER provisions predefined team or engineer accounts.
NEVER modifies existing users' roles, names, activation status, or passwords.
"""

from __future__ import annotations

import os

from django.core.management.base import BaseCommand

from apps.accounts.models import CustomUser, normalize_email_address
from apps.profiles.models import ManagerProfile


class Command(BaseCommand):
    help = "Idempotently ensure the initial HSE Manager account exists from env vars without altering existing users."

    def handle(self, *args, **options):
        mgr_email = normalize_email_address(os.getenv("HSE_BOOTSTRAP_MANAGER_EMAIL", ""))
        mgr_pass = os.getenv("HSE_BOOTSTRAP_MANAGER_PASSWORD", "")
        mgr_name = (os.getenv("HSE_BOOTSTRAP_MANAGER_NAME", "HSE Manager") or "HSE Manager").strip()

        if not mgr_email or not mgr_pass:
            self.stdout.write(
                "Initial HSE Manager bootstrap env vars not set; skipping bootstrap."
            )
            return

        existing = CustomUser.objects.filter(email__iexact=mgr_email).first()
        if existing is None:
            manager = CustomUser.objects.create_manager(
                email=mgr_email,
                full_name=mgr_name,
                password=mgr_pass,
                must_change_password=False,
            )
            ManagerProfile.objects.get_or_create(user=manager)
            self.stdout.write(self.style.SUCCESS(f"Created initial HSE Manager: {mgr_email}"))
            return

        if existing.is_hse_manager:
            ManagerProfile.objects.get_or_create(user=existing)
        self.stdout.write(
            f"Account already exists for {mgr_email}; leaving role, name, status, and password untouched."
        )
