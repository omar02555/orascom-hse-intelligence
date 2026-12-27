"""Idempotent environment-driven provisioning for the official ORASCOM HSE team accounts.

NEVER hardcodes passwords. Requires HSE_BOOTSTRAP_TEAM_PASSWORD in the environment.
Does not print or log password values.
"""

from __future__ import annotations

import os

from django.core.management.base import BaseCommand

from apps.accounts.models import CustomUser, normalize_email_address
from apps.profiles.models import EngineerProfile, ManagerProfile

OFFICIAL_TEAM_SPEC = [
    {
        "email": "nader.mohamed@orascom.com",
        "full_name": "Eng. Nader Mohamed",
        "role": CustomUser.Role.HSE_MANAGER,
        "is_staff": True,
        "profile_cls": ManagerProfile,
    },
    {
        "email": "eng.beshnona@gmail.com",
        "full_name": "Eng. Bishnona Yacoub",
        "role": CustomUser.Role.HSE_TEAM_LEADER,
        "is_staff": False,
        "profile_cls": EngineerProfile,
    },
    {
        "email": "omarradwan781@gmail.com",
        "full_name": "Eng. Omar Radwan",
        "role": CustomUser.Role.SENIOR_HSE_SUPERVISOR,
        "is_staff": False,
        "profile_cls": EngineerProfile,
    },
    {
        "email": "youssefmortada420@gmail.com",
        "full_name": "Eng. Youssef Mortada",
        "role": CustomUser.Role.SENIOR_HSE_SUPERVISOR,
        "is_staff": False,
        "profile_cls": EngineerProfile,
    },
]


class Command(BaseCommand):
    help = "Idempotently provision the 4 official ORASCOM HSE team accounts from HSE_BOOTSTRAP_TEAM_PASSWORD."

    def handle(self, *args, **options):
        team_password = os.getenv("HSE_BOOTSTRAP_TEAM_PASSWORD", "")
        if not team_password:
            self.stdout.write(
                self.style.WARNING(
                    "HSE_BOOTSTRAP_TEAM_PASSWORD is not set; skipping team provisioning."
                )
            )
            return

        require_change = (
            os.getenv("HSE_BOOTSTRAP_TEAM_REQUIRE_CHANGE", "true").strip().lower()
            == "true"
        )
        reset_existing_passwords = (
            os.getenv("HSE_BOOTSTRAP_TEAM_RESET_PASSWORDS", "false").strip().lower()
            == "true"
        )

        manager_ref = None
        for entry in OFFICIAL_TEAM_SPEC:
            email = normalize_email_address(entry["email"])
            role = entry["role"]
            is_staff = entry["is_staff"]
            full_name = entry["full_name"]
            profile_cls = entry["profile_cls"]

            user = CustomUser.objects.filter(email__iexact=email).first()
            if user is None:
                user = CustomUser.objects.create_user(
                    email=email,
                    full_name=full_name,
                    password=team_password,
                    role=role,
                    is_staff=is_staff,
                    is_active=True,
                    account_status=CustomUser.AccountStatus.ACTIVE,
                    must_change_password=require_change,
                    created_by=manager_ref,
                )
                profile_cls.objects.get_or_create(user=user)
                self.stdout.write(self.style.SUCCESS(f"Created {role}: {email}"))
            else:
                changed_fields = []
                if user.role != role:
                    user.role = role
                    changed_fields.append("role")
                if user.full_name != full_name:
                    user.full_name = full_name
                    changed_fields.append("full_name")
                if user.is_staff != is_staff:
                    user.is_staff = is_staff
                    changed_fields.append("is_staff")
                if user.account_status != CustomUser.AccountStatus.ACTIVE:
                    user.account_status = CustomUser.AccountStatus.ACTIVE
                    changed_fields.append("account_status")
                if not user.is_active:
                    user.is_active = True
                    changed_fields.append("is_active")
                if reset_existing_passwords:
                    user.set_password(team_password)
                    user.must_change_password = require_change
                    changed_fields.extend(["password", "must_change_password"])
                if changed_fields:
                    changed_fields.append("updated_at")
                    user.save(update_fields=list(dict.fromkeys(changed_fields)))
                profile_cls.objects.get_or_create(user=user)
                self.stdout.write(f"Ensured {role}: {email} (updated={bool(changed_fields)})")

            if role == CustomUser.Role.HSE_MANAGER:
                manager_ref = user
