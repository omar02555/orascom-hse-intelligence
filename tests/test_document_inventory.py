"""Verification tests for local ORASCOM source documents and required Milestone 1 docs."""

from __future__ import annotations

import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


REQUIRED_DOCS = [
    "docs/SOURCE_DOCUMENT_REGISTER.md",
    "docs/COMPANY_PROCEDURE_MAPPING.md",
    "docs/STANDARDS_RETRIEVAL_SPECIFICATION.md",
    "docs/UNRESOLVED_DOCUMENT_REQUIREMENTS.md",
    "docs/NEW_SYSTEM_BLUEPRINT.md",
    "docs/SYSTEM_ARCHITECTURE.md",
    "docs/DATABASE_SCHEMA.md",
    "docs/USER_ACCESS_MATRIX.md",
    "docs/ENGINEER_WORKFLOW.md",
    "docs/MANAGER_WORKFLOW.md",
    "docs/AI_ANALYSIS_ARCHITECTURE.md",
    "docs/AI_PERFORMANCE_METHODOLOGY.md",
    "docs/STANDARDS_AND_PROCEDURES_RETRIEVAL.md",
    "docs/MIGRATION_PLAN.md",
]


def test_all_14_required_docs_exist_and_are_non_empty():
    for rel in REQUIRED_DOCS:
        p = ROOT / rel
        assert p.exists(), f"Missing required doc: {rel}"
        assert len(p.read_text(encoding="utf-8").strip()) > 300


def test_all_83_orascom_source_documents_copied_and_verified():
    src_dir = ROOT / "source_documents" / "orascom" / "working_procedures"
    files = [f for f in src_dir.iterdir() if not f.name.startswith(".")]
    assert len(files) == 83

    inv = json.loads((ROOT / "docs" / "source_inventory.json").read_text(encoding="utf-8"))
    assert inv["total_files"] == 83
    assert inv["pdf_count"] == 80
    assert inv["total_pdf_pages"] == 1132
