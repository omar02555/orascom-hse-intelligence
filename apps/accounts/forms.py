"""Forms for Email Login, First-Login Password Change, and Manager Engineer Creation."""

from __future__ import annotations

from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import CustomUser, normalize_email_address


class EmailLoginForm(forms.Form):
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "name@orascom-hse.local"}
        ),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def clean_email(self) -> str:
        return normalize_email_address(self.cleaned_data["email"])


class FirstLoginPasswordChangeForm(forms.Form):
    current_password = forms.CharField(
        label="Current Temporary Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    new_password = forms.CharField(
        label="New Password (minimum 12 characters)",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_new_password = forms.CharField(
        label="Confirm New Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, user: CustomUser, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self) -> str:
        current = self.cleaned_data["current_password"]
        if not self.user.check_password(current):
            raise forms.ValidationError("Current password is incorrect.")
        return current

    def clean(self):
        cleaned = super().clean()
        current = cleaned.get("current_password")
        new_pw = cleaned.get("new_password")
        confirm = cleaned.get("confirm_new_password")
        if new_pw and confirm and new_pw != confirm:
            self.add_error("confirm_new_password", "New passwords do not match.")
        if current and new_pw and current == new_pw:
            self.add_error(
                "new_password",
                "New password must differ from your temporary initial password.",
            )
        if new_pw:
            validate_password(new_pw, user=self.user)
        return cleaned


class CreateEngineerForm(forms.Form):
    """Official fields: Full Name, Email, Initial Password, Confirm, plus optional Role (default HSE_ENGINEER)."""

    full_name = forms.CharField(
        max_length=150,
        min_length=2,
        label="Full Name",
    )
    email = forms.EmailField(
        max_length=254,
        label="Email Address",
    )
    role = forms.ChoiceField(
        label="Account Role",
        required=False,
        initial=CustomUser.Role.HSE_ENGINEER,
        choices=[
            (CustomUser.Role.HSE_TEAM_LEADER, "HSE Team Leader"),
            (CustomUser.Role.SENIOR_HSE_SUPERVISOR, "Senior HSE Supervisor"),
            (CustomUser.Role.HSE_ENGINEER, "HSE Engineer"),
            (CustomUser.Role.SITE_ENGINEER, "Site Engineer (Limited Access)"),
        ],
    )
    initial_password = forms.CharField(
        label="Initial Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_initial_password = forms.CharField(
        label="Confirm Initial Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_role(self) -> str:
        val = (self.cleaned_data.get("role") or "").strip().upper()
        if not val:
            return CustomUser.Role.HSE_ENGINEER
        if val not in (
            CustomUser.Role.HSE_TEAM_LEADER,
            CustomUser.Role.SENIOR_HSE_SUPERVISOR,
            CustomUser.Role.HSE_ENGINEER,
            CustomUser.Role.SITE_ENGINEER,
        ):
            raise forms.ValidationError("Invalid role selection.")
        return val

    def clean_full_name(self) -> str:
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Full name must be at least 2 characters.")
        return name

    def clean_email(self) -> str:
        email = normalize_email_address(self.cleaned_data["email"])
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get("initial_password")
        confirm = cleaned.get("confirm_initial_password")
        if pw and confirm and pw != confirm:
            self.add_error("confirm_initial_password", "Initial passwords do not match.")
        if pw:
            validate_password(pw)
        return cleaned


class ResetEngineerPasswordForm(forms.Form):
    new_temporary_password = forms.CharField(
        label="New Temporary Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_temporary_password = forms.CharField(
        label="Confirm Temporary Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, target_user: CustomUser | None = None, **kwargs):
        self.target_user = target_user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get("new_temporary_password")
        confirm = cleaned.get("confirm_temporary_password")
        if pw and confirm and pw != confirm:
            self.add_error("confirm_temporary_password", "Temporary passwords do not match.")
        if pw:
            validate_password(pw, user=self.target_user)
        return cleaned
