"""Management command to locally ingest and embed all ORASCOM Working Procedures.

Reads files strictly from `source_documents/orascom/working_procedures/`, extracts
page-level chunks, computes local CPU embeddings, and stores every revision in
`PENDING_CONTROLLED_COPY_VERIFICATION` state (never auto-approving by filename).
"""

from __future__ import annotations

import pathlib
import re

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.audit.services import log_audit_event
from apps.company_procedures.ingestion import extract_local_document, infer_category
from apps.company_procedures.local_embeddings import encode_local_texts
from apps.company_procedures.models import (
    CompanyProcedure,
    ProcedureExcerpt,
    ProcedureRevision,
)

DISCREPANCY_NOTES = {
    "HSE-P-57": "Three-way revision conflict: filename rev. 3, cover Issue 06, header Rev 07.",
    "HSE-P-19": "Date conflict: cover Issue 05 Nov 2024 vs running header November 2022.",
    "HSE-P-32": "Filename rev. 3 vs body Rev 04.",
    "HSE-P-77": "Filename rev. 3 vs body Rev 02.",
    "HSE-P-62": "Duplicate file pair detected (8-second XMP metadata delta).",
    "HSE-P-10": "Cross-procedure hole-cover conflict with HSE-P-75 (18mm/1.1m vs 9mm/1.0m).",
    "HSE-P-75": "Cross-procedure hole-cover conflict with HSE-P-10 (9mm/1.0m vs 18mm/1.1m).",
}


def _parse_register_metadata(root: pathlib.Path) -> dict[str, dict]:
    reg_path = root / "docs" / "SOURCE_DOCUMENT_REGISTER.md"
    if not reg_path.exists():
        return {}
    by_file: dict[str, dict] = {}
    for line in reg_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or "`" not in line:
            continue
        cols = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        if len(cols) >= 12 and cols[0].isdigit():
            fname = cols[8].strip("`")
            by_file[fname] = {
                "code": cols[1].strip("`"),
                "title": cols[2],
                "rev": cols[3],
                "date": cols[4],
                "dept": cols[6],
                "activities": cols[7],
            }
    return by_file


class Command(BaseCommand):
    help = "Ingest and locally index all ORASCOM Working Procedures without external network calls."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Optional limit on number of files (0 = all files).",
        )

    def handle(self, *args, **options):
        root = pathlib.Path(settings.BASE_DIR)
        src_dir = pathlib.Path(settings.SOURCE_DOCUMENTS_ROOT) / "orascom" / "working_procedures"
        if not src_dir.exists():
            self.stderr.write(f"Source directory not found: {src_dir}")
            return

        reg_meta = _parse_register_metadata(root)
        files = sorted(p for p in src_dir.iterdir() if not p.name.startswith("."))
        if options["limit"] > 0:
            files = files[: options["limit"]]

        new_revisions = 0
        total_chunks = 0

        for path in files:
            extracted = extract_local_document(path)
            if ProcedureRevision.objects.filter(sha256=extracted.sha256).exists():
                continue

            meta = reg_meta.get(path.name, {})
            doc_code = meta.get("code") or extracted.document_code
            if path.name == "P-62 Vibration Management (rev. 3) (2).pdf":
                doc_code = "HSE-P-62"
            title = meta.get("title") or path.stem
            rev_label = meta.get("rev") or extracted.revision_from_filename
            dept = meta.get("dept") or "Corporate HSE Department"
            activities = meta.get("activities") or ""
            date_label = meta.get("date") or ""
            language = "Arabic" if "(AR)" in doc_code or "arabic" in path.name.lower() else "English"

            with transaction.atomic():
                proc, _ = CompanyProcedure.objects.get_or_create(
                    document_code=doc_code,
                    defaults={
                        "title": title[:300],
                        "department": dept[:150],
                        "applicable_activities": activities,
                        "category": infer_category(f"{title} {path.name}"),
                        "language": language,
                    },
                )
                discrepancy = DISCREPANCY_NOTES.get(doc_code, "")
                status = (
                    ProcedureRevision.VerificationStatus.FLAGGED_DISCREPANCY
                    if discrepancy
                    else ProcedureRevision.VerificationStatus.PENDING_CONTROLLED_COPY_VERIFICATION
                )
                revision = ProcedureRevision.objects.create(
                    procedure=proc,
                    revision_label=rev_label[:80],
                    issue_date_label=date_label[:120],
                    source_filename=path.name[:255],
                    sha256=extracted.sha256,
                    page_count=extracted.page_count,
                    empty_page_count=extracted.empty_pages,
                    extraction_status=extracted.extraction_status,
                    verification_status=status,
                    is_current_active=False,
                    discrepancy_note=discrepancy,
                )
                if extracted.chunks:
                    texts = [f"{proc.document_code} {proc.title}\n{c.text}" for c in extracted.chunks]
                    vectors, emb_model = encode_local_texts(texts)
                    excerpt_objs = []
                    for idx, (chunk, vec) in enumerate(zip(extracted.chunks, vectors)):
                        excerpt_objs.append(
                            ProcedureExcerpt(
                                revision=revision,
                                page_number=chunk.page_number,
                                chunk_index=idx,
                                content=chunk.text,
                                content_sha256=chunk.chunk_sha256,
                                embedding_bytes=vec.astype("float32").tobytes(),
                                embedding_model=emb_model,
                                is_unreadable_flagged=chunk.is_unreadable_flagged,
                            )
                        )
                    ProcedureExcerpt.objects.bulk_create(excerpt_objs, batch_size=250)
                    total_chunks += len(excerpt_objs)
                new_revisions += 1

        log_audit_event(
            action="ORASCOM_PROCEDURES_INGESTED_LOCALLY",
            actor_email="system",
            target_type="company_procedures",
            metadata={"new_revisions": new_revisions, "indexed_excerpts": total_chunks},
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Ingestion complete: {new_revisions} new revisions, {total_chunks} indexed excerpts."
            )
        )
