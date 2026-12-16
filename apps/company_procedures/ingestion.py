"""Local document extraction utilities for ORASCOM Working Procedures.

Merged & upgraded from HSE_DEMO-main/scripts/import_standards.py:
- Extracts page-level text from PDFs via pypdf without transmitting externally.
- Supports DOCX text extraction via python-docx (explicitly flagging unpaginated status).
- Flags legacy binary .doc and unreadable/low-text PDF pages for manual review.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import logging
import pathlib
import re

from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)


@dataclass(frozen=True)
class ExtractedChunk:
    page_number: int
    text: str
    chunk_sha256: str
    is_unreadable_flagged: bool = False


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    document_code: str
    revision_from_filename: str
    sha256: str
    page_count: int | None
    empty_pages: int
    extraction_status: str
    chunks: list[ExtractedChunk]


def chunk_page_words(text: str, max_words: int = 170, overlap_words: int = 30) -> list[str]:
    """Split page text into overlapping retrieval chunks (~512-token E5 budget)."""
    words = (text or "").split()
    if not words:
        return []
    result: list[str] = []
    offset = 0
    while offset < len(words):
        end = min(offset + max_words, len(words))
        piece = " ".join(words[offset:end])
        if len(piece) >= 20:
            result.append(piece)
        if end == len(words):
            break
        offset = max(end - overlap_words, offset + 1)
    return result


def infer_category(title_or_filename: str) -> str:
    lowered = title_or_filename.lower()
    mapping = [
        (["personal protective", "ppe"], "ppe"),
        (["housekeeping", "storage material"], "housekeeping"),
        (["fall protection", "scaffold", "ladder", "holes", "voids", "formwork"], "work_at_height"),
        (["electrical", "lock out", "loto"], "electrical"),
        (["equipment", "lifting", "traffic", "vehicle", "loading"], "lifting"),
        (["excavation"], "excavation"),
        (["fire", "welding", "cutting"], "fire_hot_work"),
        (["incident", "accident"], "near_miss"),
        (["hazard identification", "risk assessment"], "risk_assessment"),
        (["color code", "safety signs"], "signage_color_code"),
    ]
    for keywords, category in mapping:
        if any(kw in lowered for kw in keywords):
            return category
    return "other"


def extract_local_document(path: pathlib.Path) -> ExtractedDocument:
    """Extract text and page references locally from a PDF, DOCX, or legacy DOC."""
    raw_bytes = path.read_bytes()
    file_sha = hashlib.sha256(raw_bytes).hexdigest()

    code_match = re.match(r"^P-(\d+)", path.name, re.IGNORECASE)
    doc_code = f"HSE-P-{code_match.group(1)}" if code_match else "UNKNOWN"
    if "arabic" in path.name.lower():
        doc_code = f"{doc_code} (AR)"
    rev_match = re.search(r"rev\.?\s*(\d+)", path.name, re.IGNORECASE)
    rev_label = rev_match.group(1).zfill(2) if rev_match else "UNVERIFIED"

    ext = path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        empty_pages = sum(1 for t in pages if len(t.strip()) < 50)
        chunks: list[ExtractedChunk] = []
        for idx, page_text in enumerate(pages, start=1):
            for piece in chunk_page_words(page_text):
                chunks.append(
                    ExtractedChunk(
                        page_number=idx,
                        text=piece,
                        chunk_sha256=hashlib.sha256(
                            f"{file_sha}:{idx}:{piece}".encode("utf-8")
                        ).hexdigest(),
                    )
                )
        status = "EXTRACTED_OK" if chunks else "UNREADABLE_SCANNED_FLAGGED"
        return ExtractedDocument(
            filename=path.name,
            document_code=doc_code,
            revision_from_filename=rev_label,
            sha256=file_sha,
            page_count=len(pages),
            empty_pages=empty_pages,
            extraction_status=status,
            chunks=chunks,
        )

    if ext == ".docx":
        from docx import Document

        doc = Document(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        full_text = "\n".join(paragraphs)
        chunks = [
            ExtractedChunk(
                page_number=0,
                text=piece,
                chunk_sha256=hashlib.sha256(
                    f"{file_sha}:0:{piece}".encode("utf-8")
                ).hexdigest(),
                is_unreadable_flagged=True,
            )
            for piece in chunk_page_words(full_text)
        ]
        return ExtractedDocument(
            filename=path.name,
            document_code=doc_code,
            revision_from_filename=rev_label,
            sha256=file_sha,
            page_count=None,
            empty_pages=0,
            extraction_status="WORD_DOC_UNPAGINATED_FLAGGED",
            chunks=chunks,
        )

    return ExtractedDocument(
        filename=path.name,
        document_code=doc_code,
        revision_from_filename=rev_label,
        sha256=file_sha,
        page_count=None,
        empty_pages=0,
        extraction_status="LEGACY_DOC_REQUIRES_CONVERSION",
        chunks=[],
    )
