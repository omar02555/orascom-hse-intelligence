"""Unicode-aware BM25 lexical retrieval and hybrid RRF scoring for HSE procedures & standards.

Merged from HSE_DEMO-main/src/hse_ai/retrieval.py and rag.py:
- Supports English and Arabic Unicode tokenization.
- Enforces approved-only filtering for Engineers and Gemini drafting.
- Allows pending preview strictly for authorized HSE_MANAGER local inspection.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re


TOPIC_PATTERNS = {
    "ppe": r"helmet|vest|gloves|footwear|\bppe\b|protective equipment|harness|خوذة|سترة",
    "electrical": r"electrical|electric shock|live cable|panel|gfci|loto|arc|كهرب",
    "housekeeping": r"housekeeping|debris|blocked walkway|storage|stacking",
    "work_at_height": r"fall protection|work at height|open edge|scaffold|ladder|hole|void|guardrail",
    "lifting": r"crane|lifting|sling|rigger|banksman|hoist|load|outrigger",
    "excavation": r"excavation|trench|shoring|sloping|spoil|utility",
    "fire_hot_work": r"fire|extinguisher|welding|cutting|hot work|cylinder|flammable",
}


@dataclass(frozen=True)
class RetrievableExcerpt:
    citation_id: str
    document_code: str
    title: str
    revision: str
    page: int
    category: str
    text: str
    approved: bool
    is_superseded: bool = False


def tokenize_unicode(text: str) -> list[str]:
    """Extract Unicode alphanumeric word tokens (supports English & Arabic)."""
    return re.findall(r"[^\W_]+", (text or "").lower(), flags=re.UNICODE)


def detect_single_topic(query: str) -> str | None:
    matched = [
        category
        for category, pattern in TOPIC_PATTERNS.items()
        if re.search(pattern, query or "", re.IGNORECASE)
    ]
    return matched[0] if len(matched) == 1 else None


def lexical_bm25_retrieve(
    excerpts: list[RetrievableExcerpt],
    query: str,
    *,
    category: str | None = None,
    limit: int = 5,
    include_pending: bool = False,
) -> list[RetrievableExcerpt]:
    """Rank active approved excerpts (or pending if explicitly authorized) via BM25."""
    eligible = [
        ex
        for ex in excerpts
        if not ex.is_superseded and (ex.approved or include_pending)
    ]
    if not eligible:
        return []

    query_tokens = set(tokenize_unicode(query))
    if not query_tokens:
        return []

    doc_counters = [Counter(tokenize_unicode(f"{ex.title} {ex.text}")) for ex in eligible]
    doc_lengths = [sum(c.values()) for c in doc_counters]
    avg_len = max(sum(doc_lengths) / len(doc_counters), 1.0)
    inferred_topic = category or detect_single_topic(query)

    scored: list[tuple[float, RetrievableExcerpt]] = []
    n_docs = len(doc_counters)

    for ex, doc_tf, doc_len in zip(eligible, doc_counters, doc_lengths):
        if doc_len == 0:
            continue
        score = 0.0
        for token in query_tokens:
            tf = doc_tf.get(token, 0)
            if not tf:
                continue
            df = sum(1 for c in doc_counters if token in c)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * doc_len / avg_len))
        if score > 0:
            if inferred_topic and ex.category == inferred_topic:
                score += 1.0
            scored.append((score, ex))

    scored.sort(key=lambda pair: (-pair[0], pair[1].citation_id))

    chosen: list[RetrievableExcerpt] = []
    per_page_counts: dict[tuple[str, str, int], int] = {}
    for _, ex in scored:
        key = (ex.document_code, ex.revision, ex.page)
        if per_page_counts.get(key, 0) >= 2:
            continue
        per_page_counts[key] = per_page_counts.get(key, 0) + 1
        chosen.append(ex)
        if len(chosen) >= limit:
            break
    return chosen
