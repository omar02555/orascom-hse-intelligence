"""Secure management command to bootstrap the initial HSE Manager account."""

from __future__ import annotations

import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import CustomUser, normalize_email_address
from apps.audit.services import log_audit_event
from apps.profiles.models import ManagerProfile


class Command(BaseCommand):
    help = "Bootstrap an initial HSE_MANAGER account (no public signup allowed)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Manager email address")
        parser.add_argument("--full-name", required=True, help="Manager full name")
        parser.add_argument(
            "--password-env",
            default="HSE_MANAGER_INITIAL_PASSWORD",
            help="Environment variable containing the manager password (prompts interactively if unset).",
        )
        parser.add_argument(
            "--force-first-login-change",
            action="store_true",
            help="Require password rotation on first login.",
        )

    def handle(self, *args, **options):
        email = normalize_email_address(options["email"])
        full_name = " ".join(options["full_name"].split())
        if not email or "@" not in email:
            raise CommandError("A valid email address is required.")
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise CommandError(f"An account with email '{email}' already exists.")

        password_env = options["password_env"]
        password = os.getenv(password_env, "")
        if not password:
            password = getpass.getpass("Enter HSE Manager password (min 12 chars): ")
            confirm = getpass.getpass("Confirm HSE Manager password: ")
            if password != confirm:
                raise CommandError("Passwords do not match.")

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc

        manager = CustomUser.objects.create_manager(
            email=email,
            full_name=full_name,
            password=password,
            must_change_password=bool(options["force_first_login_change"]),
        )
        ManagerProfile.objects.get_or_create(user=manager)
        log_audit_event(
            action="HSE_MANAGER_BOOTSTRAPPED",
            actor_email=manager.email,
            actor_role=manager.role,
            target_type="custom_user",
            target_id=str(manager.id),
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"HSE Manager account bootstrapped: {manager.full_name} <{manager.email}>"
            )
        )
