"""CustomUser model (email identity, two-role access) and LoginAttempt lockout."""

from __future__ import annotations

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.functions import Lower


def normalize_email_address(email: str) -> str:
    return (email or "").strip().lower()


class CustomUserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, full_name: str, password: str, **extra_fields):
        if not email:
            raise ValueError("Email address is required.")
        if not full_name:
            raise ValueError("Full name is required.")
        normalized = normalize_email_address(email)
        user = self.model(
            email=normalized,
            full_name=" ".join(full_name.split()),
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.HSE_ENGINEER)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("must_change_password", True)
        return self._create_user(email, full_name, password, **extra_fields)

    def create_site_engineer(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.SITE_ENGINEER)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("must_change_password", True)
        return self._create_user(email, full_name, password, **extra_fields)

    def create_team_leader(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.HSE_TEAM_LEADER)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("must_change_password", True)
        return self._create_user(email, full_name, password, **extra_fields)

    def create_senior_supervisor(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.SENIOR_HSE_SUPERVISOR)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("must_change_password", True)
        return self._create_user(email, full_name, password, **extra_fields)

    def create_manager(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.HSE_MANAGER)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("must_change_password", False)
        return self._create_user(email, full_name, password, **extra_fields)

    def create_superuser(self, email: str, full_name: str, password: str, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.HSE_MANAGER)
        extra_fields.setdefault("account_status", CustomUser.AccountStatus.ACTIVE)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("must_change_password", False)
        return self._create_user(email, full_name, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        HSE_MANAGER = "HSE_MANAGER", "HSE Manager"
        HSE_TEAM_LEADER = "HSE_TEAM_LEADER", "HSE Team Leader"
        SENIOR_HSE_SUPERVISOR = "SENIOR_HSE_SUPERVISOR", "Senior HSE Supervisor"
        HSE_ENGINEER = "HSE_ENGINEER", "HSE Engineer"
        SITE_ENGINEER = "SITE_ENGINEER", "Site Engineer"

    class AccountStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, max_length=254)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=32,
        choices=Role.choices,
        default=Role.HSE_ENGINEER,
        db_index=True,
    )
    account_status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.ACTIVE,
        db_index=True,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_engineers",
    )
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = CustomUserManager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_customuser_email_ci_uniq",
            ),
        ]
        indexes = [
            models.Index(fields=["role", "account_status"]),
        ]

    @property
    def is_hse_manager(self) -> bool:
        return self.role == self.Role.HSE_MANAGER

    @property
    def is_hse_team_leader(self) -> bool:
        return self.role == self.Role.HSE_TEAM_LEADER

    @property
    def is_senior_hse_supervisor(self) -> bool:
        return self.role == self.Role.SENIOR_HSE_SUPERVISOR

    @property
    def is_hse_engineer(self) -> bool:
        return self.role == self.Role.HSE_ENGINEER

    @property
    def is_site_engineer(self) -> bool:
        return self.role == self.Role.SITE_ENGINEER

    @property
    def is_hse_leadership(self) -> bool:
        return self.role in (self.Role.HSE_MANAGER, self.Role.HSE_TEAM_LEADER)

    @property
    def is_hse_supervisory(self) -> bool:
        return self.role in (
            self.Role.HSE_MANAGER,
            self.Role.HSE_TEAM_LEADER,
            self.Role.SENIOR_HSE_SUPERVISOR,
        )

    @property
    def is_hse_staff(self) -> bool:
        return self.role in (
            self.Role.HSE_MANAGER,
            self.Role.HSE_TEAM_LEADER,
            self.Role.SENIOR_HSE_SUPERVISOR,
            self.Role.HSE_ENGINEER,
        )

    @property
    def is_account_usable(self) -> bool:
        return self.is_active and self.account_status == self.AccountStatus.ACTIVE

    def save(self, *args, **kwargs):
        self.email = normalize_email_address(self.email)
        self.full_name = " ".join((self.full_name or "").split())
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}> ({self.role})"


class LoginAttempt(models.Model):
    email_normalized = models.EmailField(max_length=254, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    attempted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-attempted_at"]
