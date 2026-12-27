"""Idempotent environment-driven account bootstrap command for cloud deployments."""

from __future__ import annotations

import os

from django.core.management.base import BaseCommand

from apps.accounts.models import CustomUser, normalize_email_address
from apps.profiles.models import EngineerProfile, ManagerProfile


class Command(BaseCommand):
    help = "Idempotently ensure configured HSE Manager and Engineer accounts exist from env vars."

    def handle(self, *args, **options):
        mgr_email = normalize_email_address(os.getenv("HSE_BOOTSTRAP_MANAGER_EMAIL", ""))
        mgr_pass = os.getenv("HSE_BOOTSTRAP_MANAGER_PASSWORD", "")
        mgr_name = (os.getenv("HSE_BOOTSTRAP_MANAGER_NAME", "HSE Manager") or "HSE Manager").strip()

        manager = None
        if mgr_email and mgr_pass:
            manager = CustomUser.objects.filter(email__iexact=mgr_email).first()
            if manager is None:
                manager = CustomUser.objects.create_manager(
                    email=mgr_email,
                    full_name=mgr_name,
                    password=mgr_pass,
                    must_change_password=False,
                )
                ManagerProfile.objects.get_or_create(user=manager)
                self.stdout.write(self.style.SUCCESS(f"Created HSE Manager: {mgr_email}"))
            else:
                ManagerProfile.objects.get_or_create(user=manager)
                self.stdout.write(f"HSE Manager already exists: {mgr_email}")

        eng_email = normalize_email_address(os.getenv("HSE_BOOTSTRAP_ENGINEER_EMAIL", ""))
        eng_pass = os.getenv("HSE_BOOTSTRAP_ENGINEER_PASSWORD", "")
        eng_name = (os.getenv("HSE_BOOTSTRAP_ENGINEER_NAME", "Senior HSE Supervisor") or "Senior HSE Supervisor").strip()

        if eng_email and eng_pass:
            eng = CustomUser.objects.filter(email__iexact=eng_email).first()
            if eng is None:
                eng = CustomUser.objects.create_user(
                    email=eng_email,
                    full_name=eng_name,
                    password=eng_pass,
                    created_by=manager,
                    must_change_password=False,
                )
                EngineerProfile.objects.get_or_create(user=eng)
                self.stdout.write(self.style.SUCCESS(f"Created HSE Engineer: {eng_email}"))
            else:
                EngineerProfile.objects.get_or_create(user=eng)
                self.stdout.write(f"HSE Engineer already exists: {eng_email}")

        if os.getenv("HSE_BOOTSTRAP_TEAM_PASSWORD", ""):
            from django.core.management import call_command

            call_command("provision_hse_team", stdout=self.stdout)
