"""Idempotent import command for ORASCOM COSHH Assessment Form PDFs (Form F-HSE-053 Rev. 05).

Imports structured chemical safety records into `ChemicalRecord` and attaches the
confidential source PDFs to `SafetyDataSheet` via `private_media_storage`.
Never fabricates CAS numbers, missing exposure limits, or manager approvals.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import CustomUser
from apps.audit.services import log_audit_event
from apps.chemical_safety.models import ChemicalRecord, SafetyDataSheet
from apps.workflows.models import WorkflowModule
from apps.workflows.services import record_timeline_event

FORM_REVISION = "F-HSE-053 Rev. 05"
FORM_ISSUE_DATE = date(2022, 2, 1)

COSHH_CATALOG: list[dict] = [
    {
        "chemical_name": "Trade spray Aerosol paint",
        "trade_name": "Trade spray Aerosol paint",
        "physical_state": ChemicalRecord.PhysicalState.AEROSOL,
        "storage_location": "All site / كل الموقع",
        "department_area": "All site",
        "ghs_classification": "Surface coloring spray (تستخدم كملونات للاسطح). Form: Liquid (Aerosol), Color: Varied / متعدد الألوان. WEL: N/A.",
        "ghs_pictograms": "Toxic; Harmful / Irritant; Environmental Hazard; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Toxic, Harmful/Irritant, Environmental Hazard, Flammable, Health Hazard. Persons at risk: Users of the product, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Body protection, Respirator",
        "storage_conditions": (
            "Suitable containers: N/A (original aerosol container). "
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Trade_Spray_Aerosol_Paint.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Zink galvanizing spray",
        "trade_name": "Zink galvanizing spray",
        "physical_state": ChemicalRecord.PhysicalState.AEROSOL,
        "storage_location": "All site / كل الموقع",
        "department_area": "All site",
        "ghs_classification": "Surface coloring / galvanizing spray (تستخدم كملونات للاسطح). Form: Liquid (Aerosol), Color: Silver / فضى. WEL: N/A.",
        "ghs_pictograms": "Toxic; Harmful / Irritant; Environmental Hazard; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Toxic, Harmful/Irritant, Environmental Hazard, Flammable, Health Hazard. Persons at risk: Users of the product, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Body protection, Respirator",
        "storage_conditions": (
            "Suitable containers: N/A (original aerosol container). "
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Zink_Galvanizing_Spray.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Acetylene",
        "trade_name": "Acetylene",
        "physical_state": ChemicalRecord.PhysicalState.GAS,
        "storage_location": "All site / كل الموقع",
        "department_area": "Cutting & Welding / All site",
        "ghs_classification": "A gas used in cutting & welding activities (غاز يستخدم في أعمال القطع واللحامات). Form: Gas, Color: Colorless / بدون لون. WEL: 2662 mg/m³ max. [NIOSH 2013].",
        "ghs_pictograms": "Flammable; Compressed Gas",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Flammable, Compressed Gas. Persons at risk: Users of the product, Members of public, Visitors, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam, Raise alarm. "
            "Isolate area around container involved in fire. Cool containers exposed to fire with water. Eliminate all ignition sources.\n"
            "Disposal: Recycle (empty cylinders should be recycled)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles",
        "storage_conditions": (
            "Suitable containers: Metal cylinders. Store in a segregated and approved area away from direct sunlight "
            "in a dry, cool, and well-ventilated area. Keep tightly closed and sealed until ready for use. "
            "Store upright with valve protection cap in place. Cylinder temperatures should not exceed 52 °C. "
            "Store away from: Oxidizers."
        ),
        "control_measures": (
            "Spillage / Gas release: Evacuate nonessential personnel. Ensure emergency procedures for accidental gas releases are in place. "
            "Stop leak if without risk. Use spark-proof tools and explosion-proof equipment."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: N/A."
        ),
        "pdf_filename": "F-HSE-053_Acetylene.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Portland Cement",
        "trade_name": "Portland Cement",
        "physical_state": ChemicalRecord.PhysicalState.POWDER,
        "storage_location": "All site / كل الموقع",
        "department_area": "Concrete & Mortars / All site",
        "ghs_classification": "Binder in concrete and mortars (يستخدم الأسمنت في أعمال الخرسانات). Form: Solid powder, Color: Grey / رمادي. WEL: 5 mg/m³ TWA [USA OSHA].",
        "ghs_pictograms": "Harmful / Irritant; Corrosive; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Corrosive, Health Hazard. Persons at risk: Users of the product, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Concrete waste, Recycle."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Dust Mask",
        "storage_conditions": (
            "Suitable containers: Plastic bags. Store in a dry, cool, and well-ventilated area. "
            "Keep container closed when not in use. Store away from: Acids, ammonium salts, and aluminum metal."
        ),
        "control_measures": (
            "Spillage: Do not breathe dust/vapor/spray mists. Do not get in eyes, on skin, or on clothing. "
            "Evacuate nonessential personnel. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material. Avoid actions that cause cement to become airborne. "
            "Use HEPA vacuum or thoroughly wet with water to clean up dust."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Portland_Cement.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Oxygen",
        "trade_name": "Oxygen",
        "physical_state": ChemicalRecord.PhysicalState.GAS,
        "storage_location": "All site / كل الموقع",
        "department_area": "Cutting & Welding / All site",
        "ghs_classification": "A gas used in cutting & welding activities (غاز يستخدم في أعمال القطع واللحامات). Form: Gas, Color: Colorless / بدون لون. WEL: None.",
        "ghs_pictograms": "Oxidizing; Compressed Gas",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Oxidizing, Compressed Gas. Persons at risk: Users of the product, Members of public, Visitors, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam, Raise alarm. "
            "Isolate area around container involved in fire. Cool containers exposed to fire with water.\n"
            "Disposal: Recycle (empty cylinders should be recycled)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles",
        "storage_conditions": (
            "Suitable containers: Metal cylinders. Store in a segregated and approved area away from direct sunlight "
            "in a dry, cool, and well-ventilated area. Keep tightly closed and sealed until ready for use. "
            "Store upright with valve protection cap in place. Cylinder temperatures should not exceed 52 °C. "
            "Store away from: Combustible materials, reducing materials, grease, oil."
        ),
        "control_measures": (
            "Spillage / Gas release: Evacuate nonessential personnel. Ensure emergency procedures for accidental gas releases are in place. "
            "Stop leak if without risk. Use spark-proof tools and explosion-proof equipment."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: N/A."
        ),
        "pdf_filename": "F-HSE-053_Oxygen.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Alkydprimer",
        "trade_name": "Alkydprimer",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Painting / All site",
        "ghs_classification": "Paint (طلاء). Form: Liquid, Color: Various color / ألوان متعددة. WEL: N/A.",
        "ghs_pictograms": "Harmful / Irritant; Environmental Hazard; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Environmental Hazard, Flammable, Health Hazard. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing materials."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Alkydprimer.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Mogas 92 Unleaded / بنزين 92",
        "trade_name": "Mogas 92 Unleaded",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Fuel / Small Engines",
        "ghs_classification": "Fuel for small engines (تستخدم كوقود للمحركات الصغيرة). Form: Liquid, Color: Pale yellow / أصفر فاتح. WEL: 300 mg/m³ TWA for vapors [ExxonMobil 2012].",
        "ghs_pictograms": "Harmful / Irritant; Environmental Hazard; Flammable",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Environmental Hazard, Flammable. Persons at risk: Users of the product, Members of public, Visitors, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam, Raise alarm. "
            "Isolate area around container involved in fire. Cool containers exposed to fire with water. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Recycle, Other. Do not cut, weld, or expose empty containers to heat or any source of ignition."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Goggles",
        "storage_conditions": (
            "Suitable containers: Metal barrels. Do not store in open or unlabeled containers. "
            "Store away from: Strong oxidizers."
        ),
        "control_measures": (
            "Spillage: Evacuate nonessential personnel. Do not discharge into drains, water courses, or onto the ground. "
            "Recover by pumping or with suitable absorbent."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Mogas_92_Unleaded.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Super Thinner",
        "trade_name": "Super Thinner",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Painting / Solvents",
        "ghs_classification": "Solvent used with paints (مذيب يستخدم مع الدهانات). Form: Liquid, Color: Colorless / شفاف. WEL: 400 mg/m³ STEL [OSHA].",
        "ghs_pictograms": "Harmful / Irritant; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Flammable, Health Hazard. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles",
        "storage_conditions": (
            "Suitable containers: High density polyethylene (HDPE). Keep only in the original container in a cool, dry, well-ventilated place "
            "away from ignition sources, heat, or flame. Store protected against freezing. Protect from direct sunlight. "
            "Store away from: Strong acids, strong bases, strong oxidizing agents."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Sources of ignition should be kept well clear. "
            "Do not discharge into drains, water courses, or onto the ground. Pick up with inert absorbent material (e.g., sand, earth)."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Super_Thinner.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Gypsum",
        "trade_name": "Gypsum",
        "physical_state": ChemicalRecord.PhysicalState.POWDER,
        "storage_location": "All site / كل الموقع",
        "department_area": "Construction Chemicals / All site",
        "ghs_classification": "Used in construction chemicals (مادة تستخدم في أعمال الإنشاءات). Form: Solid powder, Color: White / أبيض. WEL: 15 mg/m³ TWA [USA OSHA].",
        "ghs_pictograms": "Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Health Hazard. Persons at risk: Users of the product, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Concrete waste, Recycle."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Dust Mask",
        "storage_conditions": (
            "Suitable containers: Plastic bags. Store in a dry, covered area. "
            "Store away from: Oxidizers, acids."
        ),
        "control_measures": (
            "Spillage: Do not breathe dust/vapor/spray mists. Do not get in eyes, on skin, or on clothing. "
            "Evacuate nonessential personnel. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material. Avoid actions that cause powder to become airborne. "
            "Use HEPA vacuum or thoroughly wet with water to clean up dust."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Gypsum.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "جلسرين طبي (Medical Glycerin)",
        "trade_name": "جلسرين طبي",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Lubrication / All site",
        "ghs_classification": (
            "Lubricant (التشحيم). Source sheet date: 2024/11/11. "
            "Form listed on source PDF: 'Sami solid / سائلة', Color: 'ألوان متعددة'. "
            "WEL listed on source PDF: 'Xylene: 221 mg/m³ TWA [EU OEL 12/2009]' "
            "(REVIEW NOTE: verify source form for possible template carryover)."
        ),
        "ghs_pictograms": "Toxic; Harmful / Irritant",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Toxic, Harmful/Irritant. Persons at risk: Users of the product. Verify datasheet accuracy during HSE review.",
        "precautionary_statements": (
            "Fire fighting: Water spray.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Medical_Glycerin_Lubricant.pdf",
        "issue_date": date(2024, 11, 11),
    },
    {
        "chemical_name": "Fenomastic My Home Smooth Silk",
        "trade_name": "Fenomastic My Home Smooth Silk",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Painting / All site",
        "ghs_classification": "Waterborne paint (طلاء مائي). Form: Liquid, Color: Various color / ألوان متعددة. WEL: N/A.",
        "ghs_pictograms": "Harmful / Irritant",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Fenomastic_My_Home_Smooth_Silk.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Cutting Oil",
        "trade_name": "Cutting Oil",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "Mechanical W.S. / ورشة الميكانيكا",
        "department_area": "Mechanical Workshop",
        "ghs_classification": "Cutting oil (زيت تبريد). Form: Liquid, Color: Brown / بني. WEL: Not specified on source sheet.",
        "ghs_pictograms": "None marked on source F-HSE-053 Rev. 05 (verify against supplier SDS)",
        "hazard_statements": "No GHS hazard boxes checked on source F-HSE-053 Rev. 05. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Ingestion",
        "required_ppe": "Not specified on source F-HSE-053 Rev. 05 (verify against supplier SDS)",
        "storage_conditions": (
            "Suitable containers: High density polyethylene (HDPE). Do not store in open or unlabeled containers. "
            "Store away from: Strong oxidizers."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: N/A. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Cutting_Oil.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Mobil Delvac MX 15W-40",
        "trade_name": "Mobil Delvac MX 15W-40",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "Mechanical W.S. / ورشة الميكانيكا",
        "department_area": "Mechanical Workshop",
        "ghs_classification": "Engine oil (زيت موتور). Form: Liquid, Color: Brown / بني. WEL: 5 mg/m³ TWA for vapors [OSHA PEL].",
        "ghs_pictograms": "None marked on source F-HSE-053 Rev. 05 (verify against supplier SDS)",
        "hazard_statements": "No GHS hazard boxes checked on source F-HSE-053 Rev. 05. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Ingestion",
        "required_ppe": "Not specified on source F-HSE-053 Rev. 05 (verify against supplier SDS)",
        "storage_conditions": (
            "Suitable containers: High density polyethylene (HDPE). Do not store in open or unlabeled containers. "
            "Store away from: Strong oxidizers."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: N/A. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Mobil_Delvac_MX_15W40.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Gas oil / سولار",
        "trade_name": "Gas oil",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Fuel / Diesel Engines",
        "ghs_classification": "Fuel for diesel engines (تستخدم كوقود لمحركات الديزل). Form: Liquid, Color: Light colored / لون فاتح. WEL: 200 mg/m³ TWA for vapor [ExxonMobil 2016].",
        "ghs_pictograms": "Harmful / Irritant; Environmental Hazard; Flammable",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Environmental Hazard, Flammable. Persons at risk: Users of the product, Members of public, Visitors, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam, Raise alarm. "
            "Isolate area around container involved in fire. Cool containers exposed to fire with water. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Recycle, Other. Do not cut, weld, or expose empty containers to heat or any source of ignition."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Goggles",
        "storage_conditions": (
            "Suitable containers: Metal barrels. Do not store in open or unlabeled containers. "
            "Store away from: Strong oxidizers."
        ),
        "control_measures": (
            "Spillage: Evacuate nonessential personnel. Do not discharge into drains, water courses, or onto the ground. "
            "Recover by pumping or with suitable absorbent."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Gas_Oil_Solar.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "High Temperature Duct Sealant",
        "trade_name": "High Temperature Duct Sealant High Temperature",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "HVAC / Ducting",
        "ghs_classification": "High temperature sealant for heating and air conditioning ducts. Form: Liquid, Color: Red / أحمر. WEL: N/A.",
        "ghs_pictograms": "Harmful / Irritant",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_High_Temp_Duct_Sealant.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Duct Sealant",
        "trade_name": "Duct Sealant",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "HVAC / Ducting",
        "ghs_classification": "Sealant for heating and air conditioning ducts. Form: Liquid, Color: Grey / رمادي. WEL: N/A.",
        "ghs_pictograms": "Harmful / Irritant",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Duct_Sealant.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Anti-bacterial Silicone Sealant",
        "trade_name": "Anti-bacterial Silicone Sealant",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "All site",
        "ghs_classification": (
            "Multi-purpose flexible silicone sealant with anti-fungicide property to prevent mould/bacteria growth. "
            "Form: Liquid, Color: Clear/White / شفاف/أبيض. WEL: N/A."
        ),
        "ghs_pictograms": "Harmful / Irritant; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Health Hazard. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Anti_Bacterial_Silicone_Sealant.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Polyurethane Foam",
        "trade_name": "Polyurethane Foam",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Thermal Insulation / All site",
        "ghs_classification": "A specialist material used for thermal insulation and other applications. Form: Liquid, Color: Varied / متعدد الألوان. WEL: N/A.",
        "ghs_pictograms": "Harmful / Irritant; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Flammable, Health Hazard. Persons at risk: Users of the product, Other workers.",
        "precautionary_statements": (
            "Fire fighting: Carbon dioxide (CO2), Dry powder, Foam. Do not use heavy water stream to extinguish fire.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Body protection, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Do not breathe vapor/aerosol/spray mists. Do not discharge into drains, water courses, or onto the ground. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Polyurethane_Foam.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "Fenomastic Pure Colours Enamel Matt",
        "trade_name": "Fenomastic Pure Colours Enamel Matt",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Painting / All site",
        "ghs_classification": "Paint (طلاء). Form: Liquid, Color: Various color / ألوان متعددة. WEL: Xylene: 221 mg/m³ TWA [EU OEL 12/2009].",
        "ghs_pictograms": "Harmful / Irritant; Flammable; Health Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Flammable, Health Hazard. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Water spray, Carbon dioxide (CO2), Dry powder, Foam. Do not use water jet.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Respirator",
        "storage_conditions": (
            "Keep only in the original container in a cool, dry, well-ventilated place. "
            "Protect from direct sunlight. Keep away from food & drink. Eliminate all ignition sources. "
            "Store away from: Oxidizing agents, strong alkalis, strong acids."
        ),
        "control_measures": (
            "Spillage: Evacuate surrounding areas. Do not touch or walk through spilt material. Shut off all ignition sources. "
            "Do not discharge into drains, water courses, or onto the ground. Stop leak if without risk and move containers from spill area. "
            "Pick up with inert absorbent material (e.g., sand, earth) and dispose of as prescribed."
        ),
        "emergency_response": (
            "First Aid icons: First aider, Fresh air, Shower, Eye wash, Wash affected area. "
            "General: If unwell, seek medical advice. Inhalation: Go into open air and ventilate suspected area. "
            "Skin: Remove contaminated clothing; immediately flush skin with plenty of water. "
            "Eyes: Rinse cautiously with water for several minutes. Ingestion: Rinse mouth; do not induce vomiting."
        ),
        "pdf_filename": "F-HSE-053_Fenomastic_Pure_Colours_Enamel_Matt.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
    {
        "chemical_name": "MOBIL COOLANT EXTRA READY MIXED 33%",
        "trade_name": "MOBIL COOLANT EXTRA READY MIXED 33%",
        "physical_state": ChemicalRecord.PhysicalState.LIQUID,
        "storage_location": "All site / كل الموقع",
        "department_area": "Cooling / Antifreeze / All site",
        "ghs_classification": (
            "تستخدم كزيت مبرد (مضاد للتجمد). Form: Liquid, Color: Various color / ألوان متعددة. "
            "WEL: الأثيلين جليكول: استنشاق 100 مجم/م³ من الأيروسول."
        ),
        "ghs_pictograms": "Harmful / Irritant; Environmental Hazard",
        "hazard_statements": "Marked hazards on F-HSE-053 Rev. 05: Harmful/Irritant, Environmental Hazard. Persons at risk: Users of the product.",
        "precautionary_statements": (
            "Fire fighting: Not checked on source F-HSE-053 Rev. 05.\n"
            "Disposal: Hazardous waste (مخلفات خطرة)."
        ),
        "exposure_routes": "Skin, Eyes, Inhalation, Ingestion",
        "required_ppe": "Gloves, Goggles, Body protection, Footwear",
        "storage_conditions": (
            "تخزين المادة في الحاويات المغلقة الخاصة بها في مكان بارد وجاف وجيد التهوية. "
            "التخزين بعيداً عن مصادر الاشتعال والحرارة وأشعة الشمس المباشرة. "
            "الحماية من العوامل المؤكسدة القوية. "
            "التخزين بعيداً عن الطعام والشراب والملابس. يحفظ بعيداً عن متناول الأطفال."
        ),
        "control_measures": (
            "Spillage: إيقاف الانسكاب إذا كان ممكناً دون مخاطر. "
            "تغطية الانسكاب بمادة ماصة خاملة غير قابلة للاشتعال في حالة انسكاب كمية صغيرة مثل: (الرمل أو التراب). "
            "استخدام أدوات مناسبة ونظيفة لجمع المادة المنسكبة والوضع في الأماكن المناسبة للتخلص وإعادة التدوير في حاويات مناسبة ثم غلقها."
        ),
        "emergency_response": (
            "First Aid icons: Fresh air, Eye wash, Wash affected area. "
            "العين: يتم غسل العين المصابة بكمية مياه جارية نظيفة مع إبقاء العين مفتوحة واستشارة طبيب عيون إذا استمر التهيج. "
            "الجلد: يجب خلع الملابس والأحذية الملوثة ثم غسل الجلد في الحال بكمية كبيرة من الماء والصابون وإذا حدث تهيج يتم استدعاء الطبيب في الحال. "
            "الاستنشاق: يوضع المصاب في هواء نقي بعيداً عن مكان التعرض وإذا حدث تهيج الجهاز التنفسي يتم استدعاء الطبيب وفي حالة ضيق التنفس يتم استخدام جهاز تنفس صناعي أو عن طريق الفم. "
            "البلع: إذا حدث بلع يتم استدعاء الطبيب في الحال."
        ),
        "pdf_filename": "F-HSE-053_Mobil_Coolant_Extra_Ready_Mixed_33.pdf",
        "issue_date": FORM_ISSUE_DATE,
    },
]


class Command(BaseCommand):
    help = "Idempotently import the 15 ORASCOM COSHH Assessment Form PDFs (F-HSE-053 Rev. 05) into Chemical Safety."

    def add_arguments(self, parser):
        parser.add_argument(
            "--pdf-dir",
            default=str(Path(settings.BASE_DIR) / "source_documents" / "orascom" / "coshh_sds"),
            help="Directory containing the private F-HSE-053 COSHH PDF files.",
        )

    def handle(self, *args, **options):
        actor = (
            CustomUser.objects.filter(
                role=CustomUser.Role.HSE_MANAGER,
                account_status=CustomUser.AccountStatus.ACTIVE,
                is_active=True,
            ).first()
            or CustomUser.objects.filter(is_active=True).first()
        )
        if actor is None:
            self.stdout.write(
                self.style.WARNING("No active user found to attribute imported records; skipping import.")
            )
            return

        pdf_dir = Path(options["pdf_dir"])
        created_count = 0
        updated_count = 0
        sds_attached_count = 0

        for entry in COSHH_CATALOG:
            pdf_filename = entry["pdf_filename"]
            issue_date = entry["issue_date"]
            defaults = {
                "trade_name": entry["trade_name"],
                "chemical_identifier": FORM_REVISION,
                "physical_state": entry["physical_state"],
                "storage_location": entry["storage_location"],
                "department_area": entry["department_area"],
                "storage_conditions": entry["storage_conditions"],
                "ghs_classification": entry["ghs_classification"],
                "ghs_pictograms": entry["ghs_pictograms"],
                "hazard_statements": entry["hazard_statements"],
                "precautionary_statements": entry["precautionary_statements"],
                "exposure_routes": entry["exposure_routes"],
                "control_measures": entry["control_measures"],
                "emergency_response": entry["emergency_response"],
                "required_ppe": entry["required_ppe"],
                "status": ChemicalRecord.Status.HSE_REVIEW,
                "created_by": actor,
            }
            with transaction.atomic():
                chem, created = ChemicalRecord.objects.get_or_create(
                    chemical_name=entry["chemical_name"],
                    defaults=defaults,
                )
                if created:
                    created_count += 1
                    record_timeline_event(
                        module=WorkflowModule.CHEMICAL_SAFETY,
                        record_id=str(chem.id),
                        event_type="COSHH_IMPORTED",
                        summary=f"Imported {chem.chemical_name} from {FORM_REVISION}.",
                        actor=actor,
                    )
                    log_audit_event(
                        action="CHEMICAL_COSHH_IMPORTED",
                        actor=actor,
                        target_type="chemical_record",
                        target_id=str(chem.id),
                        metadata={"chemical_name": chem.chemical_name, "form": FORM_REVISION},
                    )
                else:
                    # Preserve existing manager-controlled status and approval metadata on re-runs.
                    updated_count += 1

                pdf_path = pdf_dir / pdf_filename
                if pdf_path.is_file():
                    raw_bytes = pdf_path.read_bytes()
                    digest = hashlib.sha256(raw_bytes).hexdigest()
                    if not SafetyDataSheet.objects.filter(chemical=chem, sha256=digest).exists():
                        SafetyDataSheet.objects.create(
                            chemical=chem,
                            revision=FORM_REVISION,
                            issue_date=issue_date,
                            supplier="ORASCOM Construction",
                            review_status=SafetyDataSheet.ReviewStatus.PENDING_REVIEW,
                            file=ContentFile(raw_bytes, name=pdf_filename),
                            original_filename=pdf_filename,
                            sha256=digest,
                            uploaded_by=actor,
                        )
                        sds_attached_count += 1
                else:
                    self.stdout.write(
                        self.style.WARNING(f"Missing PDF file for {chem.chemical_name}: {pdf_path}")
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"COSHH import complete: created={created_count}, existing={updated_count}, sds_attached={sds_attached_count}."
            )
        )
