"""Local retrieval of verified ORASCOM Working Procedure excerpts."""

from __future__ import annotations

from apps.company_procedures.local_embeddings import hybrid_rrf_retrieve
from apps.company_procedures.models import ProcedureExcerpt, ProcedureRevision
from apps.company_procedures.retrieval import RetrievableExcerpt


def retrieve_relevant_procedures(
    query: str,
    *,
    category: str | None = None,
    limit: int = 5,
    allow_pending_fallback: bool = False,
) -> list[dict]:
    """Retrieve relevant ORASCOM procedure excerpts strictly respecting controlled verification.

    By default, retrieves ONLY `ACTIVE_CONTROLLED` revisions. If no revisions have been
    promoted to `ACTIVE_CONTROLLED` yet and `allow_pending_fallback=True` (for local
    non-Gemini draft preview), retrieved entries are clearly tagged as
    `PENDING_CONTROLLED_COPY_VERIFICATION` and never presented as verified.
    """
    if allow_pending_fallback:
        use_pending = True
        active_qs = (
            ProcedureExcerpt.objects.select_related("revision", "revision__procedure")
            .filter(is_unreadable_flagged=False)
            .exclude(revision__verification_status=ProcedureRevision.VerificationStatus.SUPERSEDED)
        )
    else:
        use_pending = False
        active_qs = ProcedureExcerpt.objects.select_related(
            "revision", "revision__procedure"
        ).filter(
            is_unreadable_flagged=False,
            revision__is_current_active=True,
            revision__verification_status=ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED,
        )
        if not active_qs.exists():
            return []

    rows = []
    by_id: dict[str, ProcedureExcerpt] = {}
    for ex in active_qs:
        cid = str(ex.id)
        by_id[cid] = ex
        is_approved = (
            ex.revision.is_current_active
            and ex.revision.verification_status
            == ProcedureRevision.VerificationStatus.ACTIVE_CONTROLLED
        )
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
                    approved=is_approved,
                    is_superseded=False,
                ),
                bytes(ex.embedding_bytes) if ex.embedding_bytes else None,
                ex.embedding_model,
            )
        )

    ranked = hybrid_rrf_retrieve(
        rows,
        query,
        category=category,
        limit=limit,
        include_pending=use_pending,
    )

    results: list[dict] = []
    for item, score in ranked:
        obj = by_id[item.citation_id]
        results.append(
            {
                "citation_id": item.citation_id,
                "excerpt_obj": obj,
                "document_code": item.document_code,
                "title": item.title,
                "revision": item.revision,
                "page": item.page,
                "text": item.text,
                "approved": item.approved,
                "score": score,
                "obligation_tier": "COMPANY_PROCEDURE",
            }
        )
    return results
