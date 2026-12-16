from __future__ import annotations

from django import forms
from django.utils import timezone

from apps.observations.forms import _normalize_uploaded_image


class NearMissReportForm(forms.Form):
    # Project & Basic Details
    project_no = forms.CharField(
        required=False,
        initial="561",
        max_length=40,
        label="Project No. / رقم المشروع",
    )
    project_name = forms.CharField(
        required=False,
        initial="Ahmed Omar Hashem Station (A.O.H.S)",
        max_length=200,
        label="Project Name / اسم المشروع",
    )
    title = forms.CharField(max_length=200, min_length=3, label="Near Miss Title / عنوان الحادث الوشيك")
    photo = forms.FileField(
        label="Evidence Photograph (JPEG, PNG, WebP, or HEIC — max 8 MB)",
        widget=forms.FileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp,image/heic,image/heif", "capture": "environment"}
        ),
    )
    occurred_at = forms.DateTimeField(
        initial=timezone.now,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
        label="Date and Time / التاريخ والوقت",
    )
    optional_work_location = forms.CharField(
        required=False,
        max_length=200,
        label="Location / المكان",
    )
    what_happened = forms.CharField(
        min_length=10,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Description (What Happened) / وصف الحادث الوشيك",
    )
    potential_consequences = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Potential Consequences / الخطر أو العواقب المحتملة",
    )
    risk_potential = forms.ChoiceField(
        required=False,
        initial="MINOR",
        choices=[("MINOR", "Minor / بسيط"), ("MAJOR", "Major / عالى")],
        label="Risk Potential / تقييم الخطر المحتمل",
    )
    immediate_action_taken = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Immediate Action Taken / الإجراء الفوري المتخذ",
    )
    # Investigation & Recommendations for Official Form
    investigation_finding = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Investigation Finding / نتائج التحقيق (يُملأ تلقائياً لو تُرك فارغاً)",
    )
    recommendations = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Recommendations & Corrective Measures / التوصيات والإجراءات التصحيحية",
    )
    # Witnesses
    witness_1_name = forms.CharField(required=False, max_length=150, label="Witness 1 Name / اسم الشاهد الأول")
    witness_1_contact = forms.CharField(required=False, max_length=60, label="Witness 1 Contact No. / رقم التليفون")
    witness_2_name = forms.CharField(required=False, max_length=150, label="Witness 2 Name / اسم الشاهد الثاني")
    witness_2_contact = forms.CharField(required=False, max_length=60, label="Witness 2 Contact No. / رقم التليفون")
    # Signatories
    sr_hse_supervisor_name = forms.CharField(
        required=False,
        max_length=150,
        label="Sr. HSE Supervisor / مشرف أول السلامة",
    )
    safety_manager_name = forms.CharField(
        required=False,
        initial="Eng. Nader Mohamed",
        max_length=150,
        label="Safety Manager / مدير السلامة",
    )
    site_manager_name = forms.CharField(
        required=False,
        initial="Eng. John Zarif",
        max_length=150,
        label="Site Manager / مدير الموقع",
    )
    additional_comments = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Additional Comments / ملاحظات إضافية",
    )

    def clean_photo(self):
        return _normalize_uploaded_image(self.cleaned_data.get("photo"), label="near_miss_photo")
