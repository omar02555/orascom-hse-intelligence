from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import Notification


@login_required
def notification_list_view(request):
    items = Notification.objects.filter(recipient=request.user)[:50]
    return render(request, "shared/module_placeholder.html", {
        "module_title": "Notifications",
        "module_eyebrow": "SYSTEM ALERTS",
        "module_phase": "Phase C",
        "module_summary": "In-app notifications for completed ORASCOM HSE Intelligence analyses, review requests, and verified closures.",
        "items": items,
    })
