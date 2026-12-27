"""Root URL configuration for ORASCOM HSE Intelligence Platform."""

from django.urls import include, path

from apps.accounts.pwa_views import service_worker_view, web_manifest_view
from apps.accounts.views import (
    PublicSignupDisabledView,
    RoleDashboardRedirectView,
    health_check,
    set_language_view,
)

urlpatterns = [
    path("", RoleDashboardRedirectView.as_view(), name="home"),
    path("health/", health_check, name="health"),
    path("manifest.webmanifest", web_manifest_view, name="pwa_manifest"),
    path("sw.js", service_worker_view, name="pwa_sw"),
    path("i18n/set-language/", set_language_view, name="set_language"),
    path("accounts/", include("apps.accounts.urls")),
    # Public signup endpoints strictly disabled
    path("register/", PublicSignupDisabledView.as_view(), name="public_register_disabled"),
    path("signup/", PublicSignupDisabledView.as_view(), name="public_signup_disabled"),
    path("profiles/", include("apps.profiles.urls")),
    path("manager/", include("apps.accounts.manager_urls")),
    path("engineer/", include("apps.accounts.engineer_urls")),
    path("audit/", include("apps.audit.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("ai/", include("apps.ai_analysis.urls")),
    path("observations/", include("apps.observations.urls")),
    path("near-miss/", include("apps.near_miss.urls")),
    path("history/", include("apps.activity_history.urls")),
    path("performance/", include("apps.performance.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("standards/", include("apps.standards.urls")),
    path("procedures/", include("apps.company_procedures.urls")),
    path("risk-assessment/", include("apps.risk_assessment.urls")),
    path("hazid/", include("apps.hazid.urls")),
    path("hazop/", include("apps.hazop.urls")),
    path("station-pid/", include("apps.station_diagrams.urls")),
    path("workflows/", include("apps.workflows.urls")),
    path("simops/", include("apps.simops.urls")),
    path("ptw/", include("apps.ptw.urls")),
    path("environmental-audit/", include("apps.environmental_audit.urls")),
    path("chemical-safety/", include("apps.chemical_safety.urls")),
]
