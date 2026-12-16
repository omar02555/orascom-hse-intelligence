"""Egyptian Arabic site-coach localization & formal official report generator."""

from __future__ import annotations

from typing import Any

HAZARD_AR_MAP: dict[str, dict[str, Any]] = {
    "work_at_height": {
        "name": "حافة مفتوحة / فتحة أرضية بدون حماية — خطر سقوط من ارتفاع",
        "observed": "الصورة بتوضح وجود حافة مفتوحة أو فتحة أو شغل على سقالة/ارتفاع بدون درابزين حماية كامل أو غطاء مثبت.",
        "inference": "أي عامل بيشتغل أو يعدي قريب من الفتحة أو الحافة دي معرض لخطر السقوط المباشر.",
        "why_dangerous": "غياب الحاجز الثابت (الدرابزين العلوي والوسطي وحاجز القدم) معناه إن أي غلطة قدم ممكن تسبب سقوط وقعات خطيرة أو مميتة.",
        "consequences": "إصابة بالغة أو كسور أو وفاة لا قدر الله بسبب السقوط من ارتفاع أو سقوط أدوات على المارة تحت.",
        "unverifiable": [
            "الارتفاع الفعلي بالسنتيمتر وقدرة تحمل البلاطة أو السقالة على الطبيعة",
            "حالة تصريح العمل على الارتفاع (Work at Height Permit) وفحص السقالة اليومي",
        ],
        "immediate": [
            "أنت محتاج توقف الشغل فوراً عند الحافة أو الفتحة دي وتمنع أي حد يقرب لحد ما الحماية تتركب.",
        ],
        "recommended": [
            "أنت محتاج تركب درابزين حماية مزدوج (بار علوي + بار وسطي + حاجز قدم) أو تقفل الفتحة بغطاء خشبي/معدني متثبت كويس ومكتوب عليه (احذر فتحة بالأسفل).",
        ],
    },
    "electrical": {
        "name": "كابل أو معدة كهربائية مكشوفة / تالفة أو قريبة من مياه",
        "observed": "ملاحظ وجود كابل كهرباء أو فيشة أو لوحة توزيع مكشوفة أو ملامسة لأرضية رطبة في منطقة العمل.",
        "inference": "التشغيل بالوضع ده يعرض العمال لصدمة كهربائية أو قوس كهربائي (Arc Flash) أو حريق.",
        "why_dangerous": "العزل التالف أو وجود ميه جنب الكهرباء يقدر يوصل التيار فوراً لجسم العامل.",
        "consequences": "صعق كهربائي أو حروق شديدة أو توقف العمل نتيجة ماس كهربائي.",
        "unverifiable": [
            "قياس الفولت الفعلي على الكابل (لازم يتقاس بجهاز قياس معاير للتأكد من انعدام الجهد)",
            "حالة قاطع التسريب الأرضي (GFCI / ELCB) وسجل العزل والـ LOTO",
        ],
        "immediate": [
            "أنت محتاج تفصل الكهرباء فوراً وتطبق اللوك-آوت (LOTO)، وتعلق كارت أحمر (تالف) على الفيشة أو الكابل المعطوب.",
        ],
        "recommended": [
            "أنت محتاج تبدل الكابل التالف بكابل سليم معلق على حوامل معزولة بعيداً عن المياه وتراجع وجود قاطع حماية أرضية (GFCI).",
        ],
    },
    "lifting": {
        "name": "ملاحظة أمان في أعمال الرفع والونش ومنطقة الخطر",
        "observed": "يوجد ونش أو حمل معلق أو أدوات رفع (وايرات/صبّان/خطاف) محتاجة تأمين محيط الرفع وفحص فني.",
        "inference": "تواجد أفراد تحت الحمل المعلق أو استخدام صبّان غير محمية الحواف يرفع احتمال سقوط الحمل.",
        "why_dangerous": "الحمل المعلق أو دوران الونش بدون حاجز منع دخول ممكن يصيب العمال أو يقلب المعدة.",
        "consequences": "إصابة صدمية بالغة أو سقوط حمل ثقيل على أفراد أو منشآت.",
        "unverifiable": [
            "وضوح بطاقة الحمولة الآمنة (SWL) وشهادة المعايرة الستة أشهر",
            "قدرة تحمل الأرض تحت ركائز الونش وسرعة الرياح الفعلية",
        ],
        "immediate": [
            "أنت محتاج تفضي محيط الرفع فوراً وتشد شريط/حاجز منع دخول، وممنوع أي عامل يقف تحت الحمل المعلق.",
        ],
        "recommended": [
            "أنت محتاج تفحص الوايرات وقفل الخطاف (Safety Latch)، وتحط وسادات حماية على الحواف الحادة، وتوجه بحبل إرشاد (Tag Line).",
        ],
    },
    "excavation": {
        "name": "حافة حفر غير مؤمنة / احتمال انهيار جوانب أو قرب ناتج الحفر",
        "observed": "ملاحظ أعمال حفر أو ترنش محتاج تأمين الحواف، إبعاد الردم، وتوفير سلم خروج آمن.",
        "inference": "جوانب الحفر غير المدعمة أو تشوين التراب على الحافة بيزود وزن الضغط وممكن يسبب انهيار للتربة.",
        "why_dangerous": "انهيار جوانب الحفر بيحصل فجأة وممكن يدفن العامل جوه الترنش في ثواني.",
        "consequences": "اختناق أو دفن أو إصابات سحق خطيرة أو سقوط في الحفرة.",
        "unverifiable": [
            "نوع التربة وقدرة تماسكها وفحص المرافق والخطوط المدفونة تحت الأرض",
            "نتيجة فحص الغازات لو عمق الحفر أكبر من ١.٢ متر",
        ],
        "immediate": [
            "أنت محتاج تطلع العمال من الحفر فوراً لو مفيش تدعيم أو سلم قريب، وتمنع الوقوف على حافة الحفرة.",
        ],
        "recommended": [
            "أنت محتاج تبعد ناتج الحفر مسافة لا تقل عن ٦٠ سم من الحافة، وتعمل تدعيم أو ميول آمنة، وتثبت سلم بزاوية ٧٥ درجة وحواجز صلبة.",
        ],
    },
    "fire_hot_work": {
        "name": "خطر حريق / أعمال ساخنة أو تخزين أسطوانات غاز",
        "observed": "ملاحظ أعمال لحام/صاروخ أو مواد قابلة للاشتعال أو أسطوانات غاز محتاجة فصل وتثبيت.",
        "inference": "تطاير الشرر جنب مواد سريعة الاشتعال أو ترك الأسطوانات بدون تثبيت يعرض الموقع لحريق أو انفجار.",
        "why_dangerous": "الشرارة الصغيرة ممكن تولع في الكرتون أو الخشب أو السوائل القريبة خلال ثواني.",
        "consequences": "نشوب حريق بالموقع أو انفجار أسطوانات وإصابات حروق جسيمة.",
        "unverifiable": [
            "وجود تصريح العمل الساخن (Hot Work Permit) ومراقب الحريق المخصص",
            "صلاحية ضغط طفاية الحريق وتاريخ الاختبار الهيدروستاتيكي للأسطوانات",
        ],
        "immediate": [
            "أنت محتاج توقف اللحام/القطعية فوراً وتبعد أي مواد قابلة للاشتعال لمسافة آمنة وتوفر طفاية صالحة جنبك.",
        ],
        "recommended": [
            "أنت محتاج تنضف محيط ٦ أمتار من أي مواد قابلة للاشتعال، وتربط الأسطوانات رأسياً بسلاسل مع فصل الأكسجين عن الغاز، وتعين مراقب حريق.",
        ],
    },
    "ppe": {
        "name": "نقص مهمات الوقاية الشخصية أو عدم ترتيب وتنظيم الممرات",
        "observed": "ملاحظ عدم التزام كامل بمهمات الوقاية الشخصية أو وجود تشوينات ومخلفات في ممر الحركة.",
        "inference": "الممرات المسدودة أو العمل بدون خوذة/فيست/حذاء سيفتي يرفع احتمال التعثر والإصابة.",
        "why_dangerous": "أي عائق على الأرض ممكن يكعبّل العامل وهو شايل حمل، وغياب السيفتي بيكبر حجم أي إصابة.",
        "consequences": "إصابات تعثر وسقوط أو إصابات رأس/قدم أو إعاقة الخروج في الطوارئ.",
        "unverifiable": [
            "مطابقة علامات الجودة والاعتماد على الخوذة وحذاء الأمان والقفازات",
            "كارت كفاءة العامل (VOC) وتقييم مخاطر المهمة",
        ],
        "immediate": [
            "أنت محتاج تنبه العمال يلبسوا مهمات الوقاية الكاملة فوراً وتفتح الممر من أي مخلفات أو عوائق.",
        ],
        "recommended": [
            "أنت محتاج توفر مهمات الوقاية المعتمدة للعمال، وتشيل الكراكيب من الممرات، وترص المواد بطريقة آمنة على ألواح خشبية متزنة.",
        ],
    },
}

DEFAULT_HAZARD_AR = {
    "name": "ملاحظة سلامة بالموقع تحتاج فحص وتأمين ميداني",
    "observed": "الصورة المرفوعة توضح حالة عمل بالموقع تحتاج مراجعة اشتراطات السلامة والتأكد من وجود وسائل الحماية.",
    "inference": "ترك الوضع الحالي بدون فحص فعلي ممكن يسبب حادث أو إصابة أو حادث وشيك.",
    "why_dangerous": "عدم التأكد من تأمين المكان والوسائل الهندسية بيسيب العامل عرضة للخطر.",
    "consequences": "احتمال إصابة أفراد أو تلف معدات أو تكرار حادث وشيك.",
    "unverifiable": [
        "الحالة الإنشائية أو الكهربائية أو تصريح العمل الفعلية (لا تظهر بالكامل في صورة ثابتة)",
    ],
    "immediate": [
        "أنت محتاج تأمن مكان الشغل وتنزل تفحص الحالة بنفسك على الطبيعة قبل استكمال العمل.",
    ],
    "recommended": [
        "أنت محتاج تطبق الحلول التصحيحية بالتدريج من الإزالة والتحكم الهندسي ثم متابعة الإغلاق مع مدير السلامة.",
    ],
}

CONTROL_AR_TEMPLATES: dict[str, dict[str, Any]] = {
    "ELIMINATION": {
        "title": "١. إزالة الخطر من الأساس أو تنفيذ الشغل على الأرض",
        "steps": [
            "أنت محتاج تشوف لو ينفع ننفذ الشغل ده على مستوى الأرض بدل الارتفاع أو نفصل مصدر الخطر تماماً.",
            "اقفل الوصول للمنطقة الخطرة لحد ما العائق أو الفتحة تتلغي نهائياً.",
        ],
        "materials": ["أدوات تجهيز أرضية", "شريط وحواجز غلق"],
        "benefit": "بيشيل الخطر من جذوره ومش بيعتمد على حذر العامل فقط.",
        "limitations": ["قد يتطلب تنسيق مسبق مع مهندس التنفيذ قبل البدء."],
        "verification": ["تأكد إن المنطقة اتقفلت فعلياً أو الشغل اتنقل لمكان آمن."],
    },
    "SUBSTITUTION": {
        "title": "٢. استبدال المعدة التالفة أو الطريقة الخطرة ببديل آمن معتمد",
        "steps": [
            "اسحب الأداة أو الكابل أو السقالة المعيوبة فوراً وعلّق عليها كارت أحمر (خارج الخدمة).",
            "وفر بديل معتمد ومفحوص بلون الفحص الربعي الساري.",
        ],
        "materials": ["كارت عطل أحمر", "معدات/أدوات بديلة مفحوصة ومعتمدة"],
        "benefit": "بيمنع الأعطال المفاجئة للعدد والأدوات أثناء الشغل.",
        "limitations": ["يعتمد على توفر البديل المعتمد في مخزن الموقع."],
        "verification": ["راجع شهادة الفحص ولون الفحص الدوري على المعدة البديلة."],
    },
    "ENGINEERING": {
        "title": "٣. تركيب حماية هندسية ثابتة (درابزين / غطاء مثبت / قاطع حماية)",
        "steps": [
            "ركّب الحاجز الصلب (درابزين علوي ووسطي وحاجز قدم) أو غطاء فتحة متثبت كويس، أو قاطع تسريب أرضي (GFCI) حسب الحالة.",
            "تأكد من ربط كل القفازات والبراغي ومقاومة التثبيت قبل السماح لأي عامل يرجع.",
        ],
        "materials": ["مواسير وكلمبات درابزين / ألواح تغطية / قاطع حماية أرضية", "لوحة تحذير واضحة"],
        "benefit": "بيحمي كل العمال في المكان تلقائياً طوال الوقت بدون الاعتماد على التصرف الفردي.",
        "limitations": ["لازم مهندس أو شخص مختص يفحص التثبيت أو يختبر القاطع على الطبيعة."],
        "verification": ["اختبر متانة الدرابزين/الغطاء أو زر اختبار قاطع الكهرباء وسجّل ذلك."],
    },
    "TEMPORARY_RISK_REDUCTION": {
        "title": "٤. عزل مؤقت فوري للمنطقة ومنع الدخول أثناء التجهيز",
        "steps": [
            "أبعد العمال غير المختصين فوراً وحط حواجز صلبة واضحة ولوحات تحذير على مسافة آمنة.",
            "خلّي مشرف أو مراقب موجود لحد ما الحماية الدائمة تتركب وتتسلم.",
        ],
        "materials": ["حواجز أمان صلبة", "لافتات تحذيرية باللغتين"],
        "benefit": "بيوقف التعرض للخطر في نفس اللحظة أثناء تجهيز الحل الدائم.",
        "limitations": ["حل مؤقت فقط ومينفعش يكون بديل دائم عن الدرابزين أو الإغلاق الكامل."],
        "verification": ["تأكد إن الحاجز ثابت ومحدش بيعدي من وراه."],
    },
    "ADMINISTRATIVE": {
        "title": "٥. مراجعة تصريح العمل ومحاضرة بداية الوردية (Toolbox Talk) والفحص اليومي",
        "steps": [
            "اعمل محاضرة سريعة مع الطاقم (STARRT / Toolbox Talk) واشرح الخطر المطلوب تجنبه والطريقة الآمنة للشغل.",
            "راجع تصريح العمل وكارت الكفاءة وسجّل فحص يومي للمكان مع كل وردية.",
        ],
        "materials": ["نموذج محاضرة السلامة (STARRT / TBT)", "سجل فحص يومي وتصريح العمل"],
        "benefit": "بيرفع وعي الطاقم ويمنع إزالة الحواجز بالخطأ أثناء تغيّر الورديات.",
        "limitations": ["التعليمات الإدارية لوحدها لا تكفي بدون الحاجز الهندسي."],
        "verification": ["وقّع سجل الحضور وتأكد من التزام الطاقم في المرور التالي."],
    },
    "PPE": {
        "title": "٦. التأكد من لبس مهمات الوقاية الشخصية المعتمدة والمناسبة للمهمة",
        "steps": [
            "تأكد إن كل فرد في المنطقة لابس الخوذة، الفيست العاكس، حذاء الأمان، القفازات، أو حزام السقوط المربوط في نقطة معتمدة لو فيه شغل على ارتفاع.",
            "افحص الحزام والخطاف ومهمات الوقاية قبل البدء وتأكد من عدم وجود أي قطع أو تلف.",
        ],
        "materials": ["مهمات وقاية شخصية معتمدة / حزام أمان كامل بنقطة ربط معتمدة"],
        "benefit": "خط الدفاع الأخير لحماية العامل وتقليل شدة الإصابة لو حصل أي ظرف طارئ.",
        "limitations": ["مهمات الوقاية لا تزيل الخطر ويجب استخدامها مع الحواجز الهندسية."],
        "verification": ["افحص علامات الاعتماد وحالة الحزام وخطة الإنقاذ قبل الصعود."],
    },
}

UPSTREAM_AR_NOTICE = (
    "ملاحظة النظام: خادم السحابة مشغول مؤقتاً (HTTP 503)، وتم تشغيل محرك منظومة أوراسكوم الذكية للسلامة "
    "والمراجعة المحلية لإجراءات أوراسكوم مؤقتاً لحين إعادة التشغيل."
)

SYSTEM_GROUP_AR = {
    "STANDARDS_ALIGNED": "أ. حلول متوافقة مع المعايير",
    "PRACTICAL_SITE": "ب. خيارات تنفيذ عملية بالموقع",
    "ENGINEERING": "ج. تحكم هندسي",
    "ADMINISTRATIVE": "د. إجراءات إدارية وتدريب",
    "TEMPORARY_RISK_REDUCTION": "هـ. إجراءات عزل وتقليل خطر مؤقتة",
    "LONG_TERM_PREVENTIVE": "و. حلول وقائية طويلة المدى",
}

PERMANENCE_AR = {
    "TEMPORARY": "مؤقت",
    "PERMANENT": "دائم",
}

PERFORMANCE_INSIGHT_AR = {
    "No Activity History Recorded Yet": (
        "لا توجد أنشطة مسجلة لهذا المهندس حتى الآن",
        "لم يرفع هذا المهندس أي ملاحظات أو تقارير سلامة حتى الآن، وبالتالي لا يمكن استنتاج مؤشرات أداء.",
        "لا توجد سجلات أنشطة بعد؛ النظام لا يفرض مواقع أو مشاريع ثابتة مسبقاً.",
    ),
    "Narrow Observed Hazard-Category Distribution": (
        "تركّز الملاحظات في فئة مخاطر محددة",
        "التنوع في فئات المخاطر المرصودة محدود حالياً، ويلزم معرفة طبيعة مهام المهندس الميدانية قبل الحكم بعدم شمولية الفحص، لأن النظام لا يقيّد المهندس بمناطق أو مواقع مسبقة.",
        "يعكس فقط طبيعة الأنشطة المسجلة دون افتراض تجاهل أي مخاطر أخرى.",
    ),
    "Broad Multi-Category Hazard Identification": (
        "تغطية ممتازة لفئات مخاطر متنوعة",
        "تم رصد وتوثيق مخاطر عبر أكثر من فئة سلامة مختلفة مع إرفاق الأدلة المصورة.",
        "تقييم التنوع يراعي جودة الإجراء التصحيحي وليس عدد الفئات أو الصور فقط.",
    ),
    "Corrective Actions Pending Selection / Follow-Up": (
        "أنشطة بحاجة لتسجيل الإجراء التصحيحي والمتابعة",
        "لم يتم تسجيل إجراء تصحيحي منفّذ أو صور قبل/بعد لهذه الملاحظات حتى الآن. يُنصح بتوثيق ما تم تنفيذه على الموقع.",
        "قد يكون العمل تم تنفيذه على أرض الواقع لكن لم يُرفع توثيقه في المنصة بعد.",
    ),
    "Corrective Action Hierarchy & Closure Follow-Through": (
        "جودة اختيار الحلول الهندسية ومتابعة الإغلاق",
        "تم توثيق إجراءات تصحيحية ومتابعة حالة الإغلاق المعتمد من مدير السلامة بناءً على الأدلة الفعلية.",
        "يظل الإغلاق النهائي معتمداً على التحقق الميداني لمدير السلامة.",
    ),
    "Identical Image Evidence Submitted Multiple Times": (
        "تكرار رفع نفس الصورة أكثر من مرة",
        "توجد سجلات تحمل نفس بصمة الصورة الرقمية (SHA-256)؛ يرجى مراجعة ما إذا كانت متابعة لنفس العطل غير المحلول أو تكرار رفع غير مقصود.",
        "المطابقة تعتمد على البصمة الرقمية للصورة بعد معالجتها.",
    ),
}


def localize_summary(summary: str, raw_payload: dict | None, title: str, hazards_count: int, lang: str) -> str:
    if lang != "ar":
        return summary
    raw_ar = (raw_payload or {}).get("summary_ar", "")
    if raw_ar and raw_ar.strip():
        return raw_ar.strip()
    if "insufficient" in (summary or "").lower() or hazards_count == 0 and "contrast" in (summary or "").lower():
        return (
            "مراجعة منظومة أوراسكوم الذكية للسلامة: الصورة غير واضحة أو الإضاءة ضعيفة بحيث لا تكفي لتأكيد المخاطر. "
            "أنت محتاج تصور الموقع بصورة أوضح وتفحص المكان على الطبيعة."
        )
    if hazards_count > 0:
        return (
            f"تم تحليل صورة '{title}' عبر منظومة أوراسكوم الذكية للسلامة، وتم رصد {hazards_count} ملاحظة/خطر "
            "يحتاج تدخل ومتابعة منك على الموقع وفق الخطوات المبسطة بالأسفل."
        )
    return (
        f"تم فحص صورة '{title}' عبر منظومة أوراسكوم الذكية للسلامة، "
        "والمطلوب التحقق الميداني في الموقع قبل استكمال العمل."
    )


def localize_limitations(limitations: list[str], raw_payload: dict | None, lang: str) -> list[str]:
    if lang != "ar":
        return limitations
    raw_ar = (raw_payload or {}).get("limitations_ar") or []
    if raw_ar:
        return [str(item) for item in raw_ar]
    localized = []
    for item in limitations or []:
        lowered = item.lower()
        if "upstream notice" in lowered or "503" in lowered:
            localized.append(UPSTREAM_AR_NOTICE)
        elif "contrast" in lowered or "luminance" in lowered:
            localized.append("درجة وضوح أو إضاءة الصورة منخفضة؛ يرجى التقاط صورة أوضح في إضاءة جيدة.")
        elif "still photograph" in lowered or "never proves" in lowered or "structural" in lowered:
            localized.append("الصورة الفوتوغرافية وحدها لا تثبت السلامة الإنشائية أو العزل الكهربائي أو المطابقة الكاملة؛ الفحص الفعلي إلزامي.")
        else:
            localized.append("تم التحليل بواسطة منظومة أوراسكوم الذكية للسلامة مع ضرورة التحقق الميداني.")
    return localized


def localize_hazard_dict(
    haz_dict: dict[str, Any],
    raw_hazard: dict[str, Any] | None,
    lang: str,
) -> dict[str, Any]:
    if lang != "ar":
        return haz_dict

    raw = raw_hazard or {}
    cat = (haz_dict.get("hazard_category") or "").lower()
    preset = HAZARD_AR_MAP.get(cat, DEFAULT_HAZARD_AR)

    updated = dict(haz_dict)
    updated["hazard_name"] = raw.get("hazard_name_ar") or preset["name"]

    if "visual_evidence" in updated:
        updated["visual_evidence"] = raw.get("directly_observed_evidence_ar") or preset["observed"]
    if "safety_explanation" in updated:
        updated["safety_explanation"] = raw.get("reasonable_safety_inference_ar") or preset["inference"]
    if "directly_observed_evidence" in updated:
        updated["directly_observed_evidence"] = raw.get("directly_observed_evidence_ar") or preset["observed"]
    if "reasonable_safety_inference" in updated:
        updated["reasonable_safety_inference"] = raw.get("reasonable_safety_inference_ar") or preset["inference"]
    if "unverifiable_from_photograph" in updated:
        updated["unverifiable_from_photograph"] = raw.get("unverifiable_from_photograph_ar") or preset["unverifiable"]
    if "physical_checks_needed" in updated:
        updated["physical_checks_needed"] = raw.get("unverifiable_from_photograph_ar") or preset["unverifiable"]

    updated["why_it_is_dangerous"] = raw.get("why_it_is_dangerous_ar") or preset["why_dangerous"]
    updated["potential_consequences"] = raw.get("potential_consequences_ar") or preset["consequences"]
    updated["immediate_actions"] = raw.get("immediate_actions_ar") or preset["immediate"]
    if "practical_recommendations" in updated:
        updated["practical_recommendations"] = raw.get("recommended_corrective_actions_ar") or preset["recommended"]
    if "recommended_corrective_actions" in updated:
        updated["recommended_corrective_actions"] = raw.get("recommended_corrective_actions_ar") or preset["recommended"]
    return updated


def localize_solution_dict(
    sol_dict: dict[str, Any],
    raw_sol: dict[str, Any] | None,
    lang: str,
) -> dict[str, Any]:
    if lang != "ar":
        return sol_dict

    raw = raw_sol or {}
    cat = (sol_dict.get("control_category") or "ENGINEERING").upper()
    preset = CONTROL_AR_TEMPLATES.get(cat, CONTROL_AR_TEMPLATES["ENGINEERING"])

    updated = dict(sol_dict)
    updated["solution_title"] = raw.get("solution_title_ar") or preset["title"]
    updated["exact_action_steps"] = raw.get("exact_action_steps_ar") or preset["steps"]
    updated["required_materials"] = raw.get("required_materials_or_equipment_ar") or preset["materials"]
    updated["expected_safety_benefit"] = raw.get("expected_safety_benefit_ar") or preset["benefit"]
    updated["limitations"] = raw.get("limitations_ar") or preset["limitations"]
    updated["additional_verification_needed"] = (
        raw.get("additional_verification_needed_ar") or preset["verification"]
    )
    updated["implementation_method"] = preset["steps"][0]
    updated["permanence"] = PERMANENCE_AR.get(sol_dict.get("permanence", ""), sol_dict.get("permanence", ""))
    for grp_key, grp_ar in SYSTEM_GROUP_AR.items():
        if grp_key in str(sol_dict.get("solution_group_label", "")).upper() or cat == grp_key:
            updated["solution_group_label"] = grp_ar
            break
    else:
        updated["solution_group_label"] = "خيارات الحلول التصحيحية الموصى بها"
    return updated


def localize_before_after(comparison, lang: str) -> dict[str, Any] | None:
    if comparison is None:
        return None
    if lang != "ar":
        return {
            "assessment_display": comparison.get_ai_assessment_display(),
            "reported_action_taken": comparison.reported_action_taken,
            "differences": comparison.differences_between_images or [],
            "remaining": comparison.remaining_visible_hazards or [],
            "recommended": comparison.recommended_further_action or [],
        }

    assessment_ar = {
        "VISUALLY_ADDRESSED": "تمت المعالجة ظاهرياً (بانتظار التأكيد الميداني)",
        "PARTIALLY_ADDRESSED": "تمت المعالجة جزئياً",
        "NOT_VISUALLY_ADDRESSED": "لم تتم المعالجة ظاهرياً بعد",
        "INSUFFICIENT_EVIDENCE": "أدلة بصرية غير كافية للمقارنة",
        "FURTHER_PHYSICAL_VERIFICATION_REQUIRED": "مطلوب تحقق وفحص ميداني فعلي من مدير السلامة",
    }
    return {
        "assessment_display": assessment_ar.get(
            comparison.ai_assessment, comparison.get_ai_assessment_display()
        ),
        "reported_action_taken": comparison.reported_action_taken,
        "differences": [
            "يظهر تغير واضح بين صورة قبل التنفيذ وصورة بعد التنفيذ في منطقة العمل."
        ],
        "remaining": [
            "أنت محتاج تتأكد على الطبيعة من متانة التثبيت أو العزل الكهربائي وتصريح العمل، لأن الصورة وحدها لا تكفي لإغلاق الملاحظة."
        ],
        "recommended": [
            "رفع طلب الفحص والاعتماد النهائي لمدير السلامة لتوثيق الإغلاق الرسمي."
        ],
    }


def localize_performance_insight(insight, lang: str) -> dict[str, str]:
    if lang != "ar":
        return {
            "title": insight.title,
            "explanation": insight.explanation,
            "limitations": insight.limitations,
        }
    title = insight.title
    if title in PERFORMANCE_INSIGHT_AR:
        t_ar, exp_ar, lim_ar = PERFORMANCE_INSIGHT_AR[title]
        return {"title": t_ar, "explanation": exp_ar, "limitations": lim_ar}
    if "Post-Closure Recurrence" in title:
        return {
            "title": "تكرار نفس نوع الخطر بعد الإغلاق السابق",
            "explanation": "ظهر خطر مشابه بعد إغلاق ملاحظة سابقة في نفس الفئة؛ ده يشير لوجود مشكلة صيانة أو تحكم مستمرة بالموقع تحتاج علاج جذري.",
            "limitations": "المطابقة تعتمد على النص الاختياري لموقع العمل عندما يكتبه المهندس.",
        }
    if "Consistent Monitoring" in title:
        return {
            "title": "متابعة مستمرة ورصد متكرر لعناصر مختلفة في نفس الفئة",
            "explanation": "المهندس رصد أكثر من معدة أو حالة مختلفة بصور مستقلة، وده يدل على يقظة في إزالة المعدات المعيوبة وليس تكراراً سلبياً.",
            "limitations": "النظام لا يعاقب المهندس على الإبلاغ المتكرر الصحيح لنفس نوع المخاطر.",
        }
    return {
        "title": insight.title,
        "explanation": insight.explanation,
        "limitations": insight.limitations,
    }


def build_formal_official_report_context(activity, payload: dict, report_lang: str = "ar") -> dict[str, Any]:
    """Generate structured formal corporate HSE report text (Arabic Fusha or Formal English)."""
    location = activity.work_location_text or (
        "محطة أحمد عمر هاشم (مشروع رقم 561)"
        if report_lang == "ar"
        else "Ahmed Omar Hashem Station (Project No. 561)"
    )
    hazards = payload.get("hazards") or []
    solutions = payload.get("corrective_solutions") or []

    if report_lang == "ar":
        hazard_rows = []
        for idx, haz in enumerate(hazards, 1):
            obs = haz.get("directly_observed_evidence") or haz.get("visual_evidence") or ""
            rec = ", ".join(
                haz.get("recommended_corrective_actions") or haz.get("practical_recommendations") or []
            )
            hazard_rows.append(
                {
                    "index": idx,
                    "title": haz.get("hazard_name", ""),
                    "severity": haz.get("severity_band", "MEDIUM"),
                    "observation": obs,
                    "consequences": haz.get("potential_consequences", ""),
                    "directive": rec,
                }
            )
        directive_rows = [
            {
                "order": sol.get("option_order"),
                "title": sol.get("solution_title"),
                "tier": sol.get("control_category"),
                "steps": sol.get("exact_action_steps") or [],
                "verification": "; ".join(sol.get("additional_verification_needed") or []),
            }
            for sol in solutions[:5]
        ]
        return {
            "lang": "ar",
            "dir": "rtl",
            "report_title": "التقرير الفني الرسمي لفحص ومتابعة السلامة والصحة المهنية",
            "company_header": "شركة أوراسكوم للإنشاءات — إدارة السلامة والصحة المهنية (HSE)",
            "project_no": "561",
            "project_name": "محطة أحمد عمر هاشم (A.O.H.S)",
            "reference_code": f"OC-HSE-561-{str(activity.id)[:8].upper()}",
            "location": location,
            "recipient_salutation": "السادة / إدارة تنفيذ مشروع محطة أحمد عمر هاشم المحترمين،",
            "formal_preamble": (
                f"بالإشارة إلى أعمال المرور والتفتيش الميداني الدوري لإدارة السلامة والصحة المهنية بتاريخ "
                f"{activity.created_at.strftime('%Y-%m-%d')} في نطاق ({location}) بشأن الملاحظة الموثقة تحت عنوان: "
                f"«{activity.title}»، يرجى الإحاطة علماً بأن الفحص الفني للمستندات والشواهد المصورة أظهر النقاط التالية:"
            ),
            "hazard_rows": hazard_rows,
            "directive_rows": directive_rows,
            "closing_clause": (
                "بناءً على ما تقدم، تُلزم إدارة السلامة والصحة المهنية جميع أطراف التنفيذ بالالتزام الفوري بتطبيق الإجراءات التصحيحية "
                "والوقائية المذكورة أعلاه، وعدم استئناف الأعمال المتأثرة إلا بعد التحقق الميداني الفعلي واعتماد الإغلاق رسمياً من مدير السلامة والصحة المهنية."
            ),
            "labels": {
                "ref": "رقم المرجع",
                "project": "المشروع",
                "project_no": "رقم المشروع",
                "date": "تاريخ الفحص",
                "location": "الموقع / القطاع",
                "prepared_by": "إعداد مهندس السلامة",
                "status": "الحالة الحالية",
                "findings_heading": "أولاً: نتائج الفحص والملاحظات الفنية المرصودة",
                "directives_heading": "ثانياً: التوصيات والإجراءات التصحيحية المعتمدة",
                "evidence_heading": "ثالثاً: الشواهد الفوتوغرافية الموثقة",
                "signatures_heading": "رابعاً: الاعتماد والتوقيعات الرسمية",
                "col_no": "م",
                "col_hazard": "البند / وصف الخطر",
                "col_severity": "مستوى الخطورة",
                "col_obs": "الملاحظة الميدانية والأثر المحتمل",
                "col_action": "الإجراء التصحيحي الإلزامي",
                "role_eng": "مهندس / مشرف السلامة والصحة المهنية",
                "role_mgr": "مدير السلامة والصحة المهنية",
                "role_site": "مدير المشروع / الموقع",
                "sig_name": "الاسم",
                "sig_sign": "التوقيع",
                "sig_date": "التاريخ",
            },
        }

    hazard_rows = [
        {
            "index": idx,
            "title": haz.get("hazard_name", ""),
            "severity": haz.get("severity_band", "MEDIUM"),
            "observation": haz.get("directly_observed_evidence") or haz.get("visual_evidence") or "",
            "consequences": haz.get("potential_consequences", ""),
            "directive": ", ".join(
                haz.get("recommended_corrective_actions") or haz.get("practical_recommendations") or []
            ),
        }
        for idx, haz in enumerate(hazards, 1)
    ]
    directive_rows = [
        {
            "order": sol.get("option_order"),
            "title": sol.get("solution_title"),
            "tier": sol.get("control_category"),
            "steps": sol.get("exact_action_steps") or [],
            "verification": "; ".join(sol.get("additional_verification_needed") or []),
        }
        for sol in solutions[:5]
    ]
    return {
        "lang": "en",
        "dir": "ltr",
        "report_title": "OFFICIAL HSE INSPECTION & CORRECTIVE DIRECTIVE REPORT",
        "company_header": "ORASCOM CONSTRUCTION — HEALTH, SAFETY & ENVIRONMENT DEPARTMENT",
        "project_no": "561",
        "project_name": "Ahmed Omar Hashem Station (A.O.H.S)",
        "reference_code": f"OC-HSE-561-{str(activity.id)[:8].upper()}",
        "location": location,
        "recipient_salutation": "To: Project Construction & Site Management — Ahmed Omar Hashem Station,",
        "formal_preamble": (
            f"Pursuant to the HSE field inspection conducted on {activity.created_at.strftime('%Y-%m-%d')} "
            f"at {location} regarding '{activity.title}', please find below the formal safety findings "
            "and mandatory corrective directives requiring physical verification prior to closure."
        ),
        "hazard_rows": hazard_rows,
        "directive_rows": directive_rows,
        "closing_clause": (
            "All affected site operations shall implement the corrective controls detailed above immediately. "
            "Formal observation closure requires physical inspection and sign-off by the HSE Manager."
        ),
        "labels": {
            "ref": "Reference No.",
            "project": "Project Name",
            "project_no": "Project No.",
            "date": "Inspection Date",
            "location": "Sector / Location",
            "prepared_by": "Prepared By",
            "status": "Current Status",
            "findings_heading": "1. Formal Technical Safety Findings",
            "directives_heading": "2. Mandatory Corrective & Preventive Directives",
            "evidence_heading": "3. Documented Photographic Evidence",
            "signatures_heading": "4. Official Authorization & Sign-Off",
            "col_no": "#",
            "col_hazard": "Hazard / Condition",
            "col_severity": "Severity",
            "col_obs": "Observed Condition & Potential Impact",
            "col_action": "Mandatory Corrective Directive",
            "role_eng": "HSE Engineer / Sr. Supervisor",
            "role_mgr": "HSE Manager",
            "role_site": "Site / Project Manager",
            "sig_name": "Name",
            "sig_sign": "Signature",
            "sig_date": "Date",
        },
    }
