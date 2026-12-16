from django import forms
from django.core.files.base import ContentFile

from apps.observations.image_normalizer import PhotoValidationError, normalize_photo


class ProfileUpdateForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        min_length=2,
        label="Full Name",
    )
    profile_picture = forms.FileField(
        required=False,
        label="Profile Picture (JPEG, PNG, WebP, or HEIC — max 8 MB)",
    )

    def clean_full_name(self) -> str:
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Enter a valid full name.")
        return name

    def clean_profile_picture(self):
        uploaded = self.cleaned_data.get("profile_picture")
        if not uploaded:
            return None
        raw = uploaded.read()
        try:
            normalized = normalize_photo(raw)
        except PhotoValidationError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return ContentFile(normalized.jpeg_bytes, name="avatar.jpg")
