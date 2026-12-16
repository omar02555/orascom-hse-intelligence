"""Verified P&ID & engineering floor sheets for Ahmed Omar Hashem Station."""

from __future__ import annotations

from pathlib import Path
from django.conf import settings

STATION_DOCS_DIR = Path(settings.BASE_DIR) / "source_documents" / "station_diagrams"

STATION_PDF_PACKAGES = {
    "north": {
        "wing": "NORTH",
        "filename": "ahmed_omar_hashem_north_sector.pdf",
        "title_en": "Ahmed Omar Hashem Station — North Sector Layouts",
        "title_ar": "محطة أحمد عمر هاشم — مخططات القطاع الشمالي",
    },
    "south": {
        "wing": "SOUTH",
        "filename": "ahmed_omar_hashem_south_sector.pdf",
        "title_en": "Ahmed Omar Hashem Station — South Sector Layouts",
        "title_ar": "محطة أحمد عمر هاشم — مخططات القطاع الجنوبي",
    },
}

STATION_SHEETS = [
    {
        "slug": "ground-floor-north",
        "code": "AOH-PID-N-GF",
        "wing": "NORTH",
        "floor": "GROUND",
        "title_en": "Ground Floor — North Sector",
        "title_ar": "الطابق الأرضي — القطاع الشمالي",
        "description_en": "Main structural grid, north atrium circulation, electrical risers, and ground-level access doors.",
        "description_ar": "الشبكة الإنشائية الرئيسية، البهو الشمالي، الصواعد الكهربائية، ومخارج ومداخل الطابق الأرضي.",
        "filename": "ground-floor-north.png",
        "location_tag": "Ahmed Omar Hashem Station — Ground Floor North",
        "keywords": ["ground floor north", "القطاع الشمالي", "الأرضي الشمالي"],
    },
    {
        "slug": "mezzanine-floor-north",
        "code": "AOH-PID-N-MZ",
        "wing": "NORTH",
        "floor": "MEZZANINE",
        "title_en": "Mezzanine Floor — North Sector",
        "title_ar": "طابق الميزانين — القطاع الشمالي",
        "description_en": "North mezzanine walkways, void edges requiring fall-arrest guardrails, and elevated equipment rooms.",
        "description_ar": "ممرات الميزانين الشمالية، فتحات المناور وحواف السقوط التي تتطلب درابزين حماية، وغرف المعدات العلوية.",
        "filename": "mezzanine-floor-north.png",
        "location_tag": "Ahmed Omar Hashem Station — Mezzanine Floor North",
        "keywords": ["mezzanine floor north", "ميزانين الشمالي"],
    },
    {
        "slug": "first-floor-north",
        "code": "AOH-PID-N-1F",
        "wing": "NORTH",
        "floor": "FIRST",
        "title_en": "First Floor — North Sector",
        "title_ar": "الطابق الأول — القطاع الشمالي",
        "description_en": "Upper north technical corridors, twin core stairwells, and high-level slab perimeters.",
        "description_ar": "الممرات الفنية العلوية للقطاع الشمالي، الآبار التوأمية للسلالم، وحواف البلاطات المرتفعة.",
        "filename": "first-floor-north.png",
        "location_tag": "Ahmed Omar Hashem Station — First Floor North",
        "keywords": ["first floor north", "الأول الشمالي"],
    },
    {
        "slug": "ground-floor-south",
        "code": "AOH-PID-S-GF",
        "wing": "SOUTH",
        "floor": "GROUND",
        "title_en": "Ground Floor — South Sector",
        "title_ar": "الطابق الأرضي — القطاع الجنوبي",
        "description_en": "Linear south concourse grid A–Q, plant/utility cores, and ground-level escape routes.",
        "description_ar": "المحاور الطولية للقطاع الجنوبي (A–Q)، غرف المرافق والمحطات، ومسارات الهروب بالطابق الأرضي.",
        "filename": "ground-floor-south.png",
        "location_tag": "Ahmed Omar Hashem Station — Ground Floor South",
        "keywords": ["ground floor south", "الأرضي الجنوبي", "القطاع الجنوبي"],
    },
    {
        "slug": "mezzanine-floor-south",
        "code": "AOH-PID-S-MZ",
        "wing": "SOUTH",
        "floor": "MEZZANINE",
        "title_en": "Mezzanine Floor — South Sector",
        "title_ar": "طابق الميزانين — القطاع الجنوبي",
        "description_en": "South mezzanine catwalks, truss framing, open structural bays, and edge protection boundaries.",
        "description_ar": "ممرات الصيانة بـميزانين الجنوب، الجمالونات المعدنية، الفتحات المفتوحة، وحدود حماية الحواف.",
        "filename": "mezzanine-floor-south.png",
        "location_tag": "Ahmed Omar Hashem Station — Mezzanine Floor South",
        "keywords": ["mezzanine floor south", "ميزانين الجنوبي"],
    },
    {
        "slug": "first-floor-south",
        "code": "AOH-PID-S-1F",
        "wing": "SOUTH",
        "floor": "FIRST",
        "title_en": "First Floor — South Sector",
        "title_ar": "الطابق الأول — القطاع الجنوبي",
        "description_en": "South wing upper cores along structural axes A–Q and elevated installation zones.",
        "description_ar": "القلوب العلوية للقطاع الجنوبي على طول المحاور الإنشائية A–Q ومناطق التركيبات المرتفعة.",
        "filename": "first-floor-south.png",
        "location_tag": "Ahmed Omar Hashem Station — First Floor South",
        "keywords": ["first floor south", "الأول الجنوبي"],
    },
]

SHEETS_BY_SLUG = {sheet["slug"]: sheet for sheet in STATION_SHEETS}
