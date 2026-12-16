"""Seed verified international and statutory reference metadata & scope clauses.

Respects copyright: stores only verified bibliographic identifiers and brief
authorized/statutory requirement scopes (never scrapes copyrighted full texts).
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.standards.models import StandardClause, StandardsReference


VERIFIED_SEED_DATA = [
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.501",
        "title": "Duty to Have Fall Protection",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.501(b)(1) / (b)(4)",
                "Unprotected Sides, Edges & Holes",
                "Employees on walking/working surfaces with unprotected sides or edges 6 feet (1.8 m) or more above a lower level, or near floor holes, shall be protected by guardrail systems, safety net systems, or personal fall arrest systems.",
                "work_at_height",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.451",
        "title": "General Requirements for Scaffolds",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.451(b)(1) & (g)(1)",
                "Scaffold Platform Planking, Guardrails & Footing",
                "Supported scaffold platforms shall be fully planked/decked, erected on base plates and mud sills, and equipped with top rails, mid-rails, and toe-boards where fall exposure exceeds threshold height.",
                "work_at_height",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.404 / 1926.405",
        "title": "Wiring Design, Protection & Flexible Cords",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.404(b)(1) & 1926.405(a)(2)(ii)",
                "GFCI Protection & Temporary Electrical Cords",
                "All 120V temporary receptacles on construction sites require GFCI protection. Flexible cords must remain undamaged, protected from sharp edges/pinching/water, and provided with strain relief.",
                "electrical",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.651 / 1926.652",
        "title": "Specific Excavation Requirements & Protective Systems",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.651(c),(j) & 1926.652(a)",
                "Excavation Access, Spoil Setback & Cave-In Protection",
                "Provide safe ladder/ramp egress within 25 ft lateral travel in trenches >= 4 ft deep, maintain spoil piles >= 2 ft from edges, and protect workers via sloping, benching, shoring, or trench shields.",
                "excavation",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.1400",
        "title": "Cranes and Derricks in Construction",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.1424 / 1926.1425",
                "Swing Radius Barricading & Keeping Clear of Suspended Loads",
                "Barricade accessible crane swing radius areas and prohibit personnel from standing or passing beneath suspended loads.",
                "lifting",
            ),
        ],
    },
    {
        "authority": "ISO",
        "identifier": "ISO 45001",
        "title": "Occupational Health and Safety Management Systems",
        "edition": "2018",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "Clause 8.1.2",
                "Eliminating Hazards and Reducing OH&S Risks (Hierarchy of Controls)",
                "Scope summary: Apply the hierarchy of controls sequentially — eliminate hazard, substitute, engineering controls, administrative controls, and adequate PPE.",
                "other",
            ),
        ],
    },
    {
        "authority": "ISO",
        "identifier": "ISO 17776",
        "title": "Petroleum and Natural Gas Industries — Hazard Identification Tools",
        "edition": "2016",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "Section 5",
                "Structured HAZID Guideword Workshop Methodology",
                "Scope summary: Systematic identification of major accident hazards, causes, top events, consequences, and safeguards using structured guidewords.",
                "risk_assessment",
            ),
        ],
    },
    {
        "authority": "IEC",
        "identifier": "IEC 61882",
        "title": "Hazard and Operability Studies (HAZOP Studies) — Application Guide",
        "edition": "2016",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "Section 6",
                "Node Definition and Parameter + Guideword Deviation Examination",
                "Scope summary: Partition process into nodes with defined design intent and examine parameter/guideword deviations for causes, consequences, and safeguards.",
                "risk_assessment",
            ),
        ],
    },
    {
        "authority": "NFPA",
        "identifier": "NFPA 70E",
        "title": "Standard for Electrical Safety in the Workplace",
        "edition": "2024",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "Article 120 / 130",
                "Establishing an Electrically Safe Work Condition & Arc-Flash Controls",
                "Scope summary: De-energize, lock out/tag out, verify zero energy with calibrated test instrument, or apply energized electrical work permit and arc-rated PPE boundaries.",
                "electrical",
            ),
        ],
    },
    {
        "authority": "NFPA",
        "identifier": "NFPA 10 / NFPA 51B",
        "title": "Portable Fire Extinguishers & Fire Prevention During Hot Work",
        "edition": "2022 / 2024",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "NFPA 51B Ch. 5",
                "35-Foot Hot Work Clearance & Fire Watch",
                "Scope summary: Relocate or shield combustibles away from hot work sparks, maintain unobstructed fire extinguisher access, and assign a trained fire watch.",
                "fire_hot_work",
            ),
        ],
    },
    {
        "authority": "ASME",
        "identifier": "ASME B30.9",
        "title": "Slings",
        "edition": "2021",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": True,
        "clauses": [
            (
                "Chapter 9-1 / 9-5",
                "Sling Identification, Edge Protection & Removal Criteria",
                "Scope summary: Slings must display legible rated load tags, use corner softeners on sharp edges, never be knotted, and be removed from service when damaged.",
                "lifting",
            ),
        ],
    },
    {
        "authority": "EGYPTIAN_LAW",
        "identifier": "Egyptian Labor Law No. 12 / 2003 (Book V) & Ministerial Decree 211 / 2003",
        "title": "Occupational Safety, Health and Work Environment Protection",
        "edition": "2003",
        "obligation_tier": "MANDATORY_LEGAL",
        "copyright_restricted": False,
        "clauses": [
            (
                "Book V Art. 208-215",
                "Statutory Workplace Hazard Prevention & PPE Provision",
                "Statutory requirement: Employers must protect workers against mechanical, electrical, fall, chemical, and fire hazards and supply suitable protective equipment without charge.",
                "ppe",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.95 / 1926.96 / 1926.100",
        "title": "Criteria for Personal Protective Equipment (Head, Foot, Eye & Body)",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.95(a), 1926.96 & 1926.100(a)",
                "Mandatory Head, Protective Footwear & High-Visibility PPE",
                "Protective equipment including head protection (hard hats), protective safety footwear, eye/face shields, and high-visibility garments shall be provided, used, and maintained in a sanitary and reliable condition wherever impact, falling-object, penetration, or struck-by hazards exist.",
                "ppe",
            ),
        ],
    },
    {
        "authority": "OSHA",
        "identifier": "29 CFR 1926.1053",
        "title": "Ladders and Safe Elevated Access",
        "edition": "Current CFR",
        "obligation_tier": "INTERNATIONAL_STANDARD",
        "copyright_restricted": False,
        "clauses": [
            (
                "1926.1053(b)(1) & (b)(4)-(6)",
                "Portable Ladder Extension, Securing & Prohibited Cross-Brace Climbing",
                "Ladders shall extend at least 3 feet (0.9 m) above the upper landing surface, be secured against displacement, used only for their designed purpose, and never substituted by climbing cross-braces or makeshift framing.",
                "work_at_height",
            ),
        ],
    },
]


class Command(BaseCommand):
    help = "Idempotently seed verified international and Egyptian statutory HSE references."

    def handle(self, *args, **options):
        created_refs = 0
        created_clauses = 0
        for entry in VERIFIED_SEED_DATA:
            ref, was_created = StandardsReference.objects.get_or_create(
                authority=entry["authority"],
                identifier=entry["identifier"],
                edition=entry["edition"],
                defaults={
                    "title": entry["title"],
                    "obligation_tier": entry["obligation_tier"],
                    "verification_status": StandardsReference.VerificationStatus.VERIFIED,
                    "copyright_restricted": entry["copyright_restricted"],
                },
            )
            if was_created:
                created_refs += 1
            for clause_num, heading, excerpt, category in entry["clauses"]:
                _, c_created = StandardClause.objects.get_or_create(
                    standard=ref,
                    clause_number=clause_num,
                    defaults={
                        "section_heading": heading,
                        "technical_scope_excerpt": excerpt,
                        "category": category,
                        "approved": True,
                    },
                )
                if c_created:
                    created_clauses += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Standards seed complete: {created_refs} references created, {created_clauses} clauses created."
            )
        )
