"""Retrieval of verified international standards and Egyptian legal clauses."""

from __future__ import annotations

from apps.company_procedures.retrieval import tokenize_unicode
from apps.standards.models import StandardClause, StandardsReference


def retrieve_relevant_standards(
    query: str,
    *,
    category: str | None = None,
    limit: int = 5,
) -> list[dict]:
    """Retrieve verified StandardClause entries matching the query & hazard category."""
    clauses = StandardClause.objects.select_related("standard").filter(
        approved=True,
        standard__verification_status=StandardsReference.VerificationStatus.VERIFIED,
    )
    q_tokens = set(tokenize_unicode(query))
    scored: list[tuple[float, StandardClause]] = []

    for clause in clauses:
        haystack = f"{clause.standard.authority} {clause.standard.identifier} {clause.section_heading} {clause.technical_scope_excerpt}"
        c_tokens = set(tokenize_unicode(haystack))
        overlap = len(q_tokens & c_tokens)
        score = float(overlap)
        if category and clause.category == category:
            score += 3.0
        if score > 0:
            scored.append((score, clause))

    scored.sort(key=lambda pair: (-pair[0], pair[1].clause_number))
    results: list[dict] = []
    for score, clause in scored[:limit]:
        results.append(
            {
                "citation_id": str(clause.id),
                "clause_obj": clause,
                "authority": clause.standard.authority,
                "identifier": clause.standard.identifier,
                "edition": clause.standard.edition,
                "title": clause.standard.title,
                "clause_number": clause.clause_number,
                "page_number": clause.page_number,
                "obligation_tier": clause.standard.obligation_tier,
                "excerpt": clause.technical_scope_excerpt,
                "score": score,
            }
        )
    return results
