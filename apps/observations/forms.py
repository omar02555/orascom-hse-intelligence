"""Forms for Shared AI Safety Analysis, Corrective Action recording, Before/After, and Manager Review."""

from __future__ import annotations

from django import forms
from django.core.files.base import ContentFile

from .image_normalizer import PhotoValidationError, normalize_photo
from .models import Activity, ManagerReview


def _normalize_uploaded_image(uploaded, label: str = "photo") -> ContentFile:
    if not uploaded:
        raise forms.ValidationError(f"Please upload a valid {label}.")
    raw = uploaded.read()
    try:
        norm = normalize_photo(raw)
    except PhotoValidationError as exc:
        raise forms.ValidationError(str(exc)) from exc
    cf = ContentFile(norm.jpeg_bytes, name=f"{label}.jpg")
    cf._normalized_meta = norm
    return cf


class PhotoSafetyAnalysisForm(forms.Form):
    photo = forms.FileField(
        label="Site Photograph (JPEG, PNG, WebP, or HEIC — max 8 MB)",
        widget=forms.FileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp,image/heic,image/heif", "capture": "environment", "data-preview-target": "capture-preview"}
        ),
    )
    analysis_type = forms.ChoiceField(
        choices=Activity.AnalysisType.choices,
        label="Analysis Type",
    )
    title = forms.CharField(
        max_length=200,
        min_length=3,
        label="Observation / Activity Title",
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Optional Description",
    )
    work_location_text = forms.CharField(
        required=False,
        max_length=200,
        label="Optional Work Location Description (free text)",
    )
    is_near_miss = forms.BooleanField(
        required=False,
        label="Mark as Near Miss Event",
    )
    yolo_confidence_threshold = forms.FloatField(
        required=False,
        min_value=0.10,
        max_value=0.90,
        initial=0.25,
        label="Object Detection Confidence Threshold (0.10–0.90)",
        widget=forms.NumberInput(attrs={"step": "0.05", "min": "0.10", "max": "0.90"}),
    )

    def clean_photo(self):
        return _normalize_uploaded_image(self.cleaned_data.get("photo"), label="site_photo")


class QuickPhotoScanForm(forms.Form):
    photo = forms.FileField(
        label="Site Photograph (JPEG, PNG, WebP, or HEIC — max 8 MB)",
        widget=forms.FileInput(
            attrs={
                "accept": "image/jpeg,image/png,image/webp,image/heic,image/heif",
                "capture": "environment",
                "data-preview-target": "capture-preview",
            }
        ),
    )
    work_location_text = forms.CharField(
        max_length=200,
        min_length=2,
        label="Photo Location (select sector above or type location)",
        widget=forms.TextInput(
            attrs={"placeholder": "e.g., Ground Floor North / Turbine Hall / Mezzanine..."}
        ),
    )

    def clean_photo(self):
        return _normalize_uploaded_image(self.cleaned_data.get("photo"), label="quick_scan_photo")


class RecordCorrectiveActionForm(forms.Form):
    solution_id = forms.UUIDField(required=False, widget=forms.HiddenInput)
    action_taken = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Implemented Corrective Action",
    )
    implementation_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Implementation Notes (optional)",
    )


class BeforeAfterUploadForm(forms.Form):
    existing_activity_id = forms.UUIDField(required=False)
    title = forms.CharField(required=False, max_length=200, label="Title (for new Before/After pair)")
    work_location_text = forms.CharField(required=False, max_length=200, label="Optional Work Location")
    before_photo = forms.FileField(required=False, label="Before Photograph")
    after_photo = forms.FileField(required=True, label="After Photograph")
    reported_action_taken = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Reported Corrective Action Taken",
    )

    def clean_before_photo(self):
        uploaded = self.cleaned_data.get("before_photo")
        if not uploaded:
            return None
        return _normalize_uploaded_image(uploaded, label="before_photo")

    def clean_after_photo(self):
        return _normalize_uploaded_image(self.cleaned_data.get("after_photo"), label="after_photo")

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("existing_activity_id") and not cleaned.get("before_photo"):
            self.add_error(
                "before_photo",
                "Both a Before photograph and an After photograph are required when creating a new comparison.",
            )
        if not cleaned.get("existing_activity_id") and not (cleaned.get("title") or "").strip():
            self.add_error("title", "Title is required for a new Before/After comparison.")
        return cleaned


class ManagerReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=ManagerReview.Decision.choices, label="Verification Decision")
    comments = forms.CharField(
        min_length=3,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Reviewer Comments",
    )
    physical_verification_confirmed = forms.BooleanField(
        required=False,
        label="Confirm physical/documentary verification completed before closure",
    )
