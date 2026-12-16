from django.shortcuts import render

from apps.accounts.permissions import manager_required

from .models import AuditLog
from .services import log_audit_event


@manager_required
def audit_log_list(request):
    log_audit_event(
        action="AUDIT_LOG_VIEWED",
        actor=request.user,
        target_type="audit_log",
        request=request,
    )
    events = AuditLog.objects.all()[:200]
    return render(request, "audit/audit_log_list.html", {"events": events})
