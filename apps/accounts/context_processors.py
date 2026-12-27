"""Navigation, branding, bilingual EN/AR, and Ahmed Omar Hashem Station context processor."""

from __future__ import annotations

from .i18n import (
    ACTIVE_PROJECT,
    STATION_SECTORS,
    get_request_language,
    translate_text,
)


def role_navigation_context(request):
    lang = get_request_language(request)
    is_rtl = lang == "ar"
    active_project = {
        **ACTIVE_PROJECT,
        "name": ACTIVE_PROJECT["name_ar"] if is_rtl else ACTIVE_PROJECT["name_en"],
        "location": ACTIVE_PROJECT["location_ar"] if is_rtl else ACTIVE_PROJECT["location_en"],
    }
    localized_sectors = [
        {
            **sec,
            "label": sec["label_ar"] if is_rtl else sec["label_en"],
        }
        for sec in STATION_SECTORS
    ]

    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            "nav_items": [],
            "role_label": "",
            "ai_mode_label": translate_text("ORASCOM HSE Intelligence", lang),
            "current_lang": lang,
            "is_rtl": is_rtl,
            "text_dir": "rtl" if is_rtl else "ltr",
            "active_project": active_project,
            "station_sectors": localized_sectors,
        }

    if user.is_hse_manager:
        raw_nav = [
            {"label": "Overview Dashboard", "url_name": "manager:dashboard", "prefix": "/manager/dashboard/"},
            {"label": "Station P&ID & Layouts", "url_name": "station_diagrams:hub", "prefix": "/station-pid/"},
            {"label": "Manage Engineers", "url_name": "manager:engineer_list", "prefix": "/manager/engineers/"},
            {"label": "Engineer Performance", "url_name": "performance:manager_index", "prefix": "/performance/"},
            {"label": "All Activities", "url_name": "activity_history:manager_all", "prefix": "/history/all/"},
            {"label": "Quick Photo Scan", "url_name": "observations:quick_scan", "prefix": "/observations/quick-scan/"},
            {"label": "AI Safety Analysis", "url_name": "observations:workspace", "prefix": "/observations/"},
            {"label": "Near Miss Reports", "url_name": "near_miss:index", "prefix": "/near-miss/"},
            {"label": "SIMOPS", "url_name": "simops:index", "prefix": "/simops/"},
            {"label": "Permit to Work (PTW)", "url_name": "ptw:index", "prefix": "/ptw/"},
            {"label": "Environmental Audit Checklist", "url_name": "environmental_audit:index", "prefix": "/environmental-audit/"},
            {"label": "Chemical Safety", "url_name": "chemical_safety:index", "prefix": "/chemical-safety/"},
            {"label": "Corrective Actions (RACI)", "url_name": "workflows:action_list", "prefix": "/workflows/actions/"},
            {"label": "Shared Observations", "url_name": "workflows:shared_observations", "prefix": "/workflows/shared-observations/"},
            {"label": "Standards & Procedures", "url_name": "company_procedures:library", "prefix": "/procedures/"},
            {"label": "Risk Assessment", "url_name": "risk_assessment:index", "prefix": "/risk-assessment/"},
            {"label": "HAZID", "url_name": "hazid:index", "prefix": "/hazid/"},
            {"label": "HAZOP", "url_name": "hazop:index", "prefix": "/hazop/"},
            {"label": "System Settings", "url_name": "audit:list", "prefix": "/audit/"},
        ]
        role_label = translate_text("HSE MANAGER", lang)
    elif getattr(user, "is_hse_team_leader", False):
        raw_nav = [
            {"label": "Team Leader Dashboard", "url_name": "engineer:dashboard", "prefix": "/engineer/dashboard/"},
            {"label": "All Team Activities", "url_name": "activity_history:manager_all", "prefix": "/history/all/"},
            {"label": "Station P&ID & Layouts", "url_name": "station_diagrams:hub", "prefix": "/station-pid/"},
            {"label": "Quick Photo Scan", "url_name": "observations:quick_scan", "prefix": "/observations/quick-scan/"},
            {"label": "AI Safety Analysis", "url_name": "observations:workspace", "prefix": "/observations/"},
            {"label": "Near Miss Reports", "url_name": "near_miss:index", "prefix": "/near-miss/"},
            {"label": "SIMOPS", "url_name": "simops:index", "prefix": "/simops/"},
            {"label": "Permit to Work (PTW)", "url_name": "ptw:index", "prefix": "/ptw/"},
            {"label": "Environmental Audit Checklist", "url_name": "environmental_audit:index", "prefix": "/environmental-audit/"},
            {"label": "Chemical Safety", "url_name": "chemical_safety:index", "prefix": "/chemical-safety/"},
            {"label": "Corrective Actions (RACI)", "url_name": "workflows:action_list", "prefix": "/workflows/actions/"},
            {"label": "Shared Observations", "url_name": "workflows:shared_observations", "prefix": "/workflows/shared-observations/"},
            {"label": "Standards & Procedures", "url_name": "company_procedures:library", "prefix": "/procedures/"},
            {"label": "Risk Assessment", "url_name": "risk_assessment:index", "prefix": "/risk-assessment/"},
            {"label": "HAZID", "url_name": "hazid:index", "prefix": "/hazid/"},
            {"label": "HAZOP", "url_name": "hazop:index", "prefix": "/hazop/"},
            {"label": "My Profile", "url_name": "profiles:my_profile", "prefix": "/profiles/me/"},
        ]
        role_label = translate_text("HSE TEAM LEADER", lang)
    elif getattr(user, "is_senior_hse_supervisor", False):
        raw_nav = [
            {"label": "Supervisor Dashboard", "url_name": "engineer:dashboard", "prefix": "/engineer/dashboard/"},
            {"label": "Station P&ID & Layouts", "url_name": "station_diagrams:hub", "prefix": "/station-pid/"},
            {"label": "Quick Photo Scan", "url_name": "observations:quick_scan", "prefix": "/observations/quick-scan/"},
            {"label": "New Photo Analysis", "url_name": "observations:workspace", "prefix": "/observations/"},
            {"label": "Report Near Miss", "url_name": "near_miss:index", "prefix": "/near-miss/"},
            {"label": "Before / After Analysis", "url_name": "observations:before_after", "prefix": "/observations/before-after/"},
            {"label": "SIMOPS", "url_name": "simops:index", "prefix": "/simops/"},
            {"label": "Permit to Work (PTW)", "url_name": "ptw:index", "prefix": "/ptw/"},
            {"label": "Environmental Audit Checklist", "url_name": "environmental_audit:index", "prefix": "/environmental-audit/"},
            {"label": "Chemical Safety", "url_name": "chemical_safety:index", "prefix": "/chemical-safety/"},
            {"label": "Corrective Actions (RACI)", "url_name": "workflows:action_list", "prefix": "/workflows/actions/"},
            {"label": "Shared Observations", "url_name": "workflows:shared_observations", "prefix": "/workflows/shared-observations/"},
            {"label": "My Activity History", "url_name": "activity_history:engineer_mine", "prefix": "/history/mine/"},
            {"label": "Risk Assessment", "url_name": "risk_assessment:index", "prefix": "/risk-assessment/"},
            {"label": "HAZID", "url_name": "hazid:index", "prefix": "/hazid/"},
            {"label": "HAZOP", "url_name": "hazop:index", "prefix": "/hazop/"},
            {"label": "My Profile", "url_name": "profiles:my_profile", "prefix": "/profiles/me/"},
        ]
        role_label = translate_text("SENIOR HSE SUPERVISOR", lang)
    elif getattr(user, "is_site_engineer", False):
        raw_nav = [
            {"label": "My Dashboard", "url_name": "engineer:dashboard", "prefix": "/engineer/dashboard/"},
            {"label": "My Assigned Actions", "url_name": "workflows:action_list", "prefix": "/workflows/actions/"},
            {"label": "Shared Observations", "url_name": "workflows:shared_observations", "prefix": "/workflows/shared-observations/"},
            {"label": "Notifications", "url_name": "notifications:list", "prefix": "/notifications/"},
            {"label": "My Profile", "url_name": "profiles:my_profile", "prefix": "/profiles/me/"},
        ]
        role_label = translate_text("SITE ENGINEER", lang)
    else:
        raw_nav = [
            {"label": "My Dashboard", "url_name": "engineer:dashboard", "prefix": "/engineer/dashboard/"},
            {"label": "Station P&ID & Layouts", "url_name": "station_diagrams:hub", "prefix": "/station-pid/"},
            {"label": "Quick Photo Scan", "url_name": "observations:quick_scan", "prefix": "/observations/quick-scan/"},
            {"label": "New Photo Analysis", "url_name": "observations:workspace", "prefix": "/observations/"},
            {"label": "Report Near Miss", "url_name": "near_miss:index", "prefix": "/near-miss/"},
            {"label": "Before / After Analysis", "url_name": "observations:before_after", "prefix": "/observations/before-after/"},
            {"label": "SIMOPS", "url_name": "simops:index", "prefix": "/simops/"},
            {"label": "Permit to Work (PTW)", "url_name": "ptw:index", "prefix": "/ptw/"},
            {"label": "Environmental Audit Checklist", "url_name": "environmental_audit:index", "prefix": "/environmental-audit/"},
            {"label": "Chemical Safety", "url_name": "chemical_safety:index", "prefix": "/chemical-safety/"},
            {"label": "Corrective Actions (RACI)", "url_name": "workflows:action_list", "prefix": "/workflows/actions/"},
            {"label": "Shared Observations", "url_name": "workflows:shared_observations", "prefix": "/workflows/shared-observations/"},
            {"label": "My Activity History", "url_name": "activity_history:engineer_mine", "prefix": "/history/mine/"},
            {"label": "Risk Assessment", "url_name": "risk_assessment:index", "prefix": "/risk-assessment/"},
            {"label": "HAZID", "url_name": "hazid:index", "prefix": "/hazid/"},
            {"label": "HAZOP", "url_name": "hazop:index", "prefix": "/hazop/"},
            {"label": "My Profile", "url_name": "profiles:my_profile", "prefix": "/profiles/me/"},
        ]
        role_label = translate_text("HSE ENGINEER", lang)

    nav_items = [
        {**item, "label": translate_text(item["label"], lang)}
        for item in raw_nav
    ]

    try:
        from apps.notifications.models import Notification

        unread_count = Notification.objects.filter(recipient=user, is_read=False).count()
    except Exception:
        unread_count = 0

    return {
        "nav_items": nav_items,
        "role_label": role_label,
        "ai_mode_label": translate_text("ORASCOM HSE Intelligence", lang),
        "current_lang": lang,
        "is_rtl": is_rtl,
        "text_dir": "rtl" if is_rtl else "ltr",
        "active_project": active_project,
        "station_sectors": localized_sectors,
        "nav_unread_notifications": unread_count,
    }
