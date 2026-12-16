"""Local source document inventory & SHA-256 verification script.

Inspects all files in source_documents/orascom/working_procedures/ 100% locally
without transmitting any content externally. Outputs JSON summary for register checks.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess


ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "source_documents" / "orascom" / "working_procedures"
OUT_JSON = ROOT / "docs" / "source_inventory.json"


def pdf_page_count(path: pathlib.Path) -> int | None:
    try:
        res = subprocess.run(
            ["pdfinfo", str(path)], capture_output=True, text=True, check=False
        )
        for line in res.stdout.splitlines():
            if line.startswith("Pages:"):
                return int(line.split(":", 1)[1].strip())
    except Exception:
        return None
    return None


def pdf_text_chars(path: pathlib.Path) -> int:
    try:
        res = subprocess.run(
            ["pdftotext", str(path), "-"], capture_output=True, text=True, check=False
        )
        return len(res.stdout.strip())
    except Exception:
        return 0


def parse_code_and_rev(filename: str) -> tuple[str, str]:
    code_match = re.match(r"^P-(\d+)", filename, re.I)
    doc_code = f"HSE-P-{code_match.group(1)}" if code_match else "UNKNOWN"
    if "arabic" in filename.lower():
        doc_code = f"{doc_code} (AR)"
    rev_match = re.search(r"rev\.?\s*(\d+)", filename, re.I)
    rev = rev_match.group(1).zfill(2) if rev_match else "UNSPECIFIED_IN_FILENAME"
    return doc_code, rev


def scan_inventory() -> list[dict]:
    records = []
    for path in sorted(SOURCE_DIR.iterdir()):
        if path.name.startswith("."):
            continue
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        ext = path.suffix.lower()
        pages = pdf_page_count(path) if ext == ".pdf" else None
        text_chars = pdf_text_chars(path) if ext == ".pdf" else None
        doc_code, filename_rev = parse_code_and_rev(path.name)
        records.append(
            {
                "filename": path.name,
                "relative_path": str(path.relative_to(ROOT)),
                "extension": ext,
                "size_bytes": path.stat().st_size,
                "sha256": sha256,
                "document_code": doc_code,
                "filename_revision": filename_rev,
                "page_count": pages,
                "extracted_text_chars": text_chars,
                "verification_status": "PENDING_CONTROLLED_COPY_VERIFICATION",
            }
        )
    return records


if __name__ == "__main__":
    items = scan_inventory()
    summary = {
        "total_files": len(items),
        "pdf_count": sum(1 for i in items if i["extension"] == ".pdf"),
        "docx_count": sum(1 for i in items if i["extension"] == ".docx"),
        "doc_count": sum(1 for i in items if i["extension"] == ".doc"),
        "total_pdf_pages": sum(i["page_count"] or 0 for i in items),
        "items": items,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"Inventory complete: {summary['total_files']} files, "
        f"{summary['pdf_count']} PDFs ({summary['total_pdf_pages']} pages), "
        f"{summary['docx_count']} DOCX, {summary['doc_count']} DOC."
    )
