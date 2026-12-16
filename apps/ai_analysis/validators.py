"""Deterministic citation, quote, and safety-policy validators.

Merged & upgraded from HSE_DEMO-main/src/hse_ai/rag.py verification logic:
- Verifies that every AI-cited reference ID, document code, revision, page,
  and exact contiguous quote exists in the retrieved approved source excerpts.
- Rejects fabricated citations or altered quotes (never surfaces them as verified).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CitationSourceRecord:
    citation_id: str
    document_code: str
    title: str
    revision: str
    page: int
    text: str
    approved: bool


@dataclass(frozen=True)
class VerifiedQuoteResult:
    verified: list[dict]
    rejected_count: int
    abstained: bool
    notice: str


def verify_quotes_against_sources(
    proposed_actions: list[dict],
    retrieved_sources: list[CitationSourceRecord],
) -> VerifiedQuoteResult:
    """Verify every AI-selected citation_id and exact_quote against approved retrieved excerpts."""
    if not retrieved_sources:
        return VerifiedQuoteResult(
            verified=[],
            rejected_count=len(proposed_actions),
            abstained=True,
            notice="No matching approved reference excerpts were retrieved; abstaining from cited claims.",
        )

    by_id = {src.citation_id: src for src in retrieved_sources if src.approved}
    verified: list[dict] = []
    rejected_count = 0

    for item in proposed_actions:
        cid = item.get("citation_id", "")
        quote = item.get("exact_quote", "")
        source = by_id.get(cid)
        if not source or not quote or quote not in source.text:
            rejected_count += 1
            continue
        verified.append(
            {
                "citation_id": cid,
                "document_code": source.document_code,
                "title": source.title,
                "revision": source.revision,
                "page": source.page,
                "exact_quote": quote,
                "verification_status": "VERIFIED",
            }
        )

    if rejected_count > 0 and not verified:
        return VerifiedQuoteResult(
            verified=[],
            rejected_count=rejected_count,
            abstained=True,
            notice="Proposed citations or quotations failed deterministic source verification.",
        )

    return VerifiedQuoteResult(
        verified=verified,
        rejected_count=rejected_count,
        abstained=len(verified) == 0,
        notice=(
            "Citations verified against approved source excerpts."
            if verified
            else "No verified citations selected."
        ),
    )
