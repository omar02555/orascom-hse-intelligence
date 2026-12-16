"""Local offline multilingual embedding & hybrid Reciprocal Rank Fusion (RRF).

Supports two local CPU backends with zero external API keys:
1. Optional `intfloat/multilingual-e5-small` via sentence_transformers when installed locally.
2. Built-in `local-multilingual-hash-256` (numpy L2-normalized signed word + character-trigram
   feature hashing supporting English and Arabic Unicode queries offline).
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Iterable

import numpy as np

from .retrieval import RetrievableExcerpt, detect_single_topic, tokenize_unicode

BUILTIN_EMBEDDING_MODEL = "local-multilingual-hash-256"
EMBEDDING_DIM = 256
E5_MODEL_NAME = "intfloat/multilingual-e5-small"
_e5_encoder = None


def _hash_feature_index(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % EMBEDDING_DIM
    sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
    return idx, sign


def encode_local_texts(texts: Iterable[str]) -> tuple[np.ndarray, str]:
    """Encode texts into L2-normalized float32 embeddings locally on CPU."""
    text_list = list(texts)
    if not text_list:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32), BUILTIN_EMBEDDING_MODEL

    # Optional E5 support if sentence_transformers + cached local weights exist
    global _e5_encoder
    if os.getenv("HSE_USE_E5_LOCAL", "false").strip().lower() == "true":
        try:
            if _e5_encoder is None:
                from sentence_transformers import SentenceTransformer

                _e5_encoder = SentenceTransformer(
                    E5_MODEL_NAME, device="cpu", local_files_only=True
                )
            vecs = _e5_encoder.encode(
                text_list,
                batch_size=24,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            ).astype(np.float32)
            return vecs, E5_MODEL_NAME
        except Exception:
            pass

    matrix = np.zeros((len(text_list), EMBEDDING_DIM), dtype=np.float32)
    for row_idx, text in enumerate(text_list):
        vec = matrix[row_idx]
        tokens = tokenize_unicode(text)
        for tok in tokens:
            idx, sign = _hash_feature_index(f"w:{tok}")
            vec[idx] += sign * 1.5
            # Character trigrams help match Arabic/English morphological variants
            padded = f"<{tok}>"
            for i in range(max(len(padded) - 2, 0)):
                tri = padded[i : i + 3]
                t_idx, t_sign = _hash_feature_index(f"c:{tri}")
                vec[t_idx] += t_sign * 0.5
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
    return matrix, BUILTIN_EMBEDDING_MODEL


def hybrid_rrf_retrieve(
    excerpt_rows: list[tuple[RetrievableExcerpt, bytes | None, str]],
    query: str,
    *,
    category: str | None = None,
    limit: int = 5,
    include_pending: bool = False,
) -> list[tuple[RetrievableExcerpt, float]]:
    """Combine Unicode BM25 lexical rank + local vector cosine similarity via RRF."""
    eligible = [
        (ex, vec_bytes, emb_model)
        for ex, vec_bytes, emb_model in excerpt_rows
        if not ex.is_superseded and (ex.approved or include_pending)
    ]
    if not eligible:
        return []

    from .retrieval import lexical_bm25_retrieve

    lexical_hits = lexical_bm25_retrieve(
        [ex for ex, _, _ in eligible],
        query,
        category=category,
        limit=max(limit * 8, 40),
        include_pending=include_pending,
    )
    lexical_rank = {ex.citation_id: idx for idx, ex in enumerate(lexical_hits)}

    q_vec, q_model = encode_local_texts([query])
    q_arr = q_vec[0]

    semantic_scored: list[tuple[float, RetrievableExcerpt]] = []
    for ex, vec_bytes, emb_model in eligible:
        if vec_bytes and emb_model == q_model:
            doc_vec = np.frombuffer(vec_bytes, dtype=np.float32)
            if doc_vec.shape[0] == q_arr.shape[0]:
                sim = float(np.dot(q_arr, doc_vec))
                if sim > 0.12 or ex.citation_id in lexical_rank:
                    semantic_scored.append((sim, ex))
        elif ex.citation_id in lexical_rank:
            semantic_scored.append((0.0, ex))

    semantic_scored.sort(key=lambda pair: (-pair[0], pair[1].citation_id))
    semantic_rank = {ex.citation_id: idx for idx, (_, ex) in enumerate(semantic_scored)}

    inferred_topic = category or detect_single_topic(query)
    fused: list[tuple[float, RetrievableExcerpt]] = []
    for sim, ex in semantic_scored:
        cid = ex.citation_id
        rrf = 1.0 / (60.0 + semantic_rank[cid])
        if cid in lexical_rank:
            rrf += 1.0 / (60.0 + lexical_rank[cid])
        if inferred_topic and ex.category == inferred_topic:
            rrf += 0.015
        if ex.approved:
            rrf += 0.008
        fused.append((rrf, ex))

    fused.sort(key=lambda pair: (-pair[0], pair[1].citation_id))

    chosen: list[tuple[RetrievableExcerpt, float]] = []
    per_page: dict[tuple[str, str, int], int] = {}
    for score, ex in fused:
        key = (ex.document_code, ex.revision, ex.page)
        if per_page.get(key, 0) >= 2:
            continue
        per_page[key] = per_page.get(key, 0) + 1
        chosen.append((ex, round(score, 5)))
        if len(chosen) >= limit:
            break
    return chosen
