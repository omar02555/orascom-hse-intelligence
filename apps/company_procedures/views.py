"""Manager views for ORASCOM Working Procedures review, controlled verification, and local RAG search."""

from __future__ import annotations

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.permissions import leadership_required, manager_required
from apps.audit.services import log_audit_event

from .local_embeddings import hybrid_rrf_retrieve
from .models import CompanyProcedure, ProcedureExcerpt, ProcedureRevision
from .retrieval import RetrievableExcerpt


@leadership_required
def library_view(request):
    status_filter = request.GET.get("status", "").strip()
    q = request.GET.get("q", "").strip()

    revisions = (
        ProcedureRevision.objects.select_related("procedure", "verified_by")
        .annotate(excerpt_count=Count("excerpts"))
        .order_by("procedure__document_code", "-created_at")
    )
    if status_filter:
        revisions = revisions.filter(verification_status=status_filter)
    if q:
        revisions = revisions.filter(procedure__document_code__icontains=q) | revisions.filter(
            procedure__title__icontains=q
        )

    counts = {
        "total_procedures": CompanyProcedure.objects.count(),
        "total_revisions": ProcedureRevision.objects.count(),
        "active_controlled": ProcedureRevision.objects.filter(
            is_current_active=True,
            verification_status=ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED,
        ).count(),
        "pending_or_flagged": ProcedureRevision.objects.filter(
            is_current_active=False
        ).count(),
        "total_excerpts": ProcedureExcerpt.objects.count(),
    }

    return render(
        request,
        "company_procedures/library.html",
        {
            "revisions": revisions,
            "counts": counts,
            "status_filter": status_filter,
            "query": q,
            "statuses": ProcedureRevision.VerificationStatus.choices,
        },
    )


@leadership_required
def revision_detail_view(request, rev_id):
    revision = get_object_or_404(
        ProcedureRevision.objects.select_related("procedure", "verified_by"),
        pk=rev_id,
    )
    excerpts = revision.excerpts.all()[:60]
    return render(
        request,
        "company_procedures/revision_detail.html",
        {"revision": revision, "excerpts": excerpts},
    )


@manager_required
@require_POST
def approve_revision_view(request, rev_id):
    revision = get_object_or_404(
        ProcedureRevision.objects.select_related("procedure"),
        pk=rev_id,
    )
    acknowledged = request.POST.get("acknowledged") == "on"
    verified_rev = request.POST.get("verified_revision", "").strip() or revision.revision_label
    if not acknowledged:
        messages.error(
            request,
            "Controlled copy verification requires confirming revision currency and applicability.",
        )
        return redirect("company_procedures:revision_detail", rev_id=revision.id)

    if not verified_rev or "UNSPECIFIED" in verified_rev or "UNVERIFIED" in verified_rev:
        messages.error(
            request,
            "Provide an explicit verified revision identifier before activating this controlled copy.",
        )
        return redirect("company_procedures:revision_detail", rev_id=revision.id)

    # Supersede any prior active revision of this same procedure
    ProcedureRevision.objects.filter(
        procedure=revision.procedure, is_current_active=True
    ).exclude(pk=revision.pk).update(
        is_current_active=False,
        verification_status=ProcedureRevision.VerificationStatus.SUPERSEDED,
    )

    revision.revision_label = verified_rev[:80]
    revision.verification_status = ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED
    revision.is_current_active = True
    revision.verified_by = request.user
    revision.verified_at = timezone.now()
    revision.save(
        update_fields=[
            "revision_label",
            "verification_status",
            "is_current_active",
            "verified_by",
            "verified_at",
        ]
    )
    log_audit_event(
        action="PROCEDURE_REVISION_VERIFIED_ACTIVE",
        actor=request.user,
        target_type="procedure_revision",
        target_id=str(revision.id),
        request=request,
        metadata={
            "document_code": revision.procedure.document_code,
            "revision": revision.revision_label,
        },
    )
    messages.success(
        request,
        f"{revision.procedure.document_code} Rev {revision.revision_label} is now ACTIVE_CONTROLLED.",
    )
    return redirect("company_procedures:revision_detail", rev_id=revision.id)


@manager_required
@require_POST
def withdraw_revision_view(request, rev_id):
    revision = get_object_or_404(ProcedureRevision, pk=rev_id)
    revision.is_current_active = False
    revision.verification_status = ProcedureRevision.VerificationStatus.PENDING_CONTROLLED_COPY_VERIFICATION
    revision.save(update_fields=["is_current_active", "verification_status"])
    log_audit_event(
        action="PROCEDURE_REVISION_WITHDRAWN",
        actor=request.user,
        target_type="procedure_revision",
        target_id=str(revision.id),
        request=request,
        metadata={"document_code": revision.procedure.document_code},
    )
    messages.warning(
        request,
        f"{revision.procedure.document_code} Rev {revision.revision_label} withdrawn from active AI grounding.",
    )
    return redirect("company_procedures:revision_detail", rev_id=revision.id)


@leadership_required
def local_rag_search_view(request):
    query = request.GET.get("q", "").strip()
    include_pending = request.GET.get("include_pending") == "on"
    results = []

    if query:
        excerpts_qs = ProcedureExcerpt.objects.select_related(
            "revision", "revision__procedure"
        ).filter(is_unreadable_flagged=False)
        if not include_pending:
            excerpts_qs = excerpts_qs.filter(
                revision__is_current_active=True,
                revision__verification_status=ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED,
            )

        rows = []
        by_id = {}
        for ex in excerpts_qs:
            cid = str(ex.id)
            by_id[cid] = ex
            rows.append(
                (
                    RetrievableExcerpt(
                        citation_id=cid,
                        document_code=ex.revision.procedure.document_code,
                        title=ex.revision.procedure.title,
                        revision=ex.revision.revision_label,
                        page=ex.page_number,
                        category=ex.revision.procedure.category,
                        text=ex.content,
                        approved=ex.revision.is_current_active
                        and ex.revision.verification_status
                        == ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED,
                        is_superseded=ex.revision.verification_status
                        == ProcedureRevision.VerificationStatus.SUPERSEDED,
                    ),
                    bytes(ex.embedding_bytes) if ex.embedding_bytes else None,
                    ex.embedding_model,
                )
            )
        ranked = hybrid_rrf_retrieve(
            rows, query, limit=8, include_pending=include_pending
        )
        for item, score in ranked:
            results.append({"item": item, "score": score, "obj": by_id[item.citation_id]})

        log_audit_event(
            action="PROCEDURES_LOCAL_SEARCH",
            actor=request.user,
            target_type="company_procedures",
            request=request,
            metadata={"include_pending": include_pending, "hits": len(results)},
        )

    return render(
        request,
        "company_procedures/search.html",
        {
            "query": query,
            "include_pending": include_pending,
            "results": results,
        },
    )
