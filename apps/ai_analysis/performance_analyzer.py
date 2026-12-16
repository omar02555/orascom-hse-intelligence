"""Explainable AI Engineer Performance Analysis engine (Part 15 compliant).

Strict ethical & methodological rules:
- Never scores engineers based on activity volume alone or novelty alone.
- Never penalizes legitimate recurring hazard reporting.
- Distinguishes duplicate media hashes, multiple distinct items in one category,
  and hazards recurring after verified closure.
- Never infers ignored hazards when no project/zone assignments exist.
- Links every insight directly to supporting Activity UUIDs and allows Manager override.
- Never makes employment, disciplinary, or termination decisions.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from apps.observations.models import Activity


LIMITED_DIVERSITY_REQUIRED_STATEMENT = (
    "Limited hazard-category diversity in the submitted activity history. "
    "Additional contextual information is required before concluding that hazard coverage is inadequate."
)


def analyze_engineer_performance(engineer) -> dict:
    """Compute explainable quality, coverage, recurrence, and closure insights from DB records."""
    activities = list(
        Activity.objects.filter(engineer=engineer)
        .prefetch_related(
            "media_items",
            "ai_analyses__hazards",
            "selected_actions__solution",
            "manager_reviews",
        )
        .order_by("-created_at")
    )

    total = len(activities)
    if total == 0:
        return {
            "metrics": {
                "total_activities": 0,
                "photo_analyses": 0,
                "near_miss_reports": 0,
                "before_after_submissions": 0,
                "corrective_actions_recorded": 0,
                "verified_closures": 0,
                "distinct_hazard_categories": 0,
                "duplicate_media_count": 0,
                "post_closure_recurrences": 0,
                "completeness_rate": 0.0,
                "verified_closure_rate": 0.0,
                "hierarchy_engineering_plus_rate": 0.0,
            },
            "insights": [
                {
                    "insight_type": "REPORTING_GAP",
                    "title": "No Activity History Recorded Yet",
                    "explanation": "This engineer has not submitted any site safety activities yet. No performance conclusions can be drawn.",
                    "supporting_activity_ids": [],
                    "confidence_level": "INSUFFICIENT_EVIDENCE",
                    "limitations": "Zero submitted records; context of field duties is not assigned in this system.",
                }
            ],
        }

    category_counts: Counter[str] = Counter()
    category_activity_ids: dict[str, list[str]] = defaultdict(list)
    seen_sha256: dict[str, list[str]] = defaultdict(list)
    complete_count = 0
    actions_recorded_count = 0
    engineering_or_higher_actions = 0
    verified_closures = 0

    # Track closed hazard categories + location hints to distinguish post-closure recurrence
    closed_signatures: set[tuple[str, str]] = set()
    post_closure_recurrence_ids: list[str] = []

    # Process chronologically for recurrence after closure
    for act in reversed(activities):
        aid = str(act.id)
        has_description = bool(act.description.strip())
        has_media = act.media_items.exists()
        if has_description and has_media:
            complete_count += 1

        for media in act.media_items.all():
            seen_sha256[media.sha256].append(aid)

        selected = list(act.selected_actions.all())
        if selected:
            actions_recorded_count += 1
            for sel in selected:
                if sel.solution and sel.solution.hierarchy_rank <= 3:
                    engineering_or_higher_actions += 1

        latest = act.latest_analysis
        act_categories = set()
        if latest:
            for haz in latest.hazards.all():
                cat = haz.hazard_category
                category_counts[cat] += 1
                category_activity_ids[cat].append(aid)
                act_categories.add(cat)

        loc_key = act.work_location_text.strip().lower()
        for cat in act_categories:
            sig = (cat, loc_key)
            if sig in closed_signatures and act.status not in (
                Activity.Status.VERIFIED,
                Activity.Status.CLOSED,
            ):
                post_closure_recurrence_ids.append(aid)
            if act.status in (Activity.Status.VERIFIED, Activity.Status.CLOSED):
                closed_signatures.add(sig)

        if act.status in (Activity.Status.VERIFIED, Activity.Status.CLOSED):
            verified_closures += 1

    duplicate_media_activity_ids = sorted(
        {aid for aids in seen_sha256.values() if len(aids) > 1 for aid in aids}
    )

    distinct_categories = len(category_counts)
    completeness_rate = round((complete_count / total) * 100.0, 1)
    verified_closure_rate = round((verified_closures / total) * 100.0, 1)
    hierarchy_rate = (
        round((engineering_or_higher_actions / actions_recorded_count) * 100.0, 1)
        if actions_recorded_count
        else 0.0
    )

    insights: list[dict] = []

    # 1. Legitimate recurring category vs exact duplicate vs post-closure recurrence
    if category_counts:
        top_cat, top_count = category_counts.most_common(1)[0]
        top_ids = sorted(set(category_activity_ids[top_cat]))
        if post_closure_recurrence_ids:
            insights.append(
                {
                    "insight_type": "REPEATED_PATTERN",
                    "title": f"Post-Closure Recurrence Detected in '{top_cat}'",
                    "explanation": (
                        f"Similar hazards recurred after prior verified closure ({len(post_closure_recurrence_ids)} follow-on activity record(s)). "
                        "This indicates a potential systemic maintenance or site-control persistence issue rather than poor engineer reporting."
                    ),
                    "supporting_activity_ids": sorted(set(post_closure_recurrence_ids)),
                    "confidence_level": "HIGH",
                    "limitations": "Location matching uses optional free-text work location when provided.",
                }
            )
        elif top_count >= 2 and not duplicate_media_activity_ids:
            insights.append(
                {
                    "insight_type": "STRENGTH",
                    "title": f"Consistent Monitoring of '{top_cat}' Across Distinct Items",
                    "explanation": (
                        f"Submitted {top_count} distinct photographic findings under '{top_cat}' with unique evidence hashes. "
                        "Repeatedly identifying distinct defective items and recording actions demonstrates diligent hazard removal, not redundant reporting."
                    ),
                    "supporting_activity_ids": top_ids,
                    "confidence_level": "HIGH",
                    "limitations": "No automated penalty applies to repeated legitimate hazard reporting.",
                }
            )

    if duplicate_media_activity_ids:
        insights.append(
            {
                "insight_type": "REPEATED_PATTERN",
                "title": "Identical Image Evidence Submitted Multiple Times",
                "explanation": (
                    f"{len(duplicate_media_activity_ids)} activity record(s) share an identical normalized image SHA-256 hash. "
                    "Review whether these represent unresolved follow-ups on the same physical defect or accidental duplicate uploads."
                ),
                "supporting_activity_ids": duplicate_media_activity_ids,
                "confidence_level": "HIGH",
                "limitations": "Exact SHA-256 matches identify identical re-uploaded image payloads after normalization.",
            }
        )

    # 2. Hazard category diversity check (strictly non-assuming!)
    if total >= 2 and distinct_categories <= 1:
        only_cat = next(iter(category_counts.keys()), "unspecified")
        insights.append(
            {
                "insight_type": "KNOWLEDGE_OR_COVERAGE_NOTE",
                "title": "Narrow Observed Hazard-Category Distribution",
                "explanation": (
                    f"{LIMITED_DIVERSITY_REQUIRED_STATEMENT} "
                    f"(Observed submissions focus on '{only_cat}'. Because engineers have no assigned projects or zones in this system, "
                    "the platform does not infer that other hazards were missed or ignored.)"
                ),
                "supporting_activity_ids": [str(a.id) for a in activities[:10]],
                "confidence_level": "MEDIUM",
                "limitations": "Inspection scope, task mix, and site exposure context are not stored at account level.",
            }
        )
    elif distinct_categories >= 3:
        insights.append(
            {
                "insight_type": "STRENGTH",
                "title": "Broad Multi-Category Hazard Identification",
                "explanation": (
                    f"Identified hazards across {distinct_categories} distinct safety categories "
                    f"({', '.join(sorted(category_counts.keys()))}) with documented evidence."
                ),
                "supporting_activity_ids": [str(a.id) for a in activities[:10]],
                "confidence_level": "HIGH",
                "limitations": "Category breadth reflects submitted work only and is evaluated alongside action quality, not volume alone.",
            }
        )

    # 3. Corrective action & verified closure quality
    if actions_recorded_count > 0:
        action_ids = [str(a.id) for a in activities if a.selected_actions.exists()]
        insights.append(
            {
                "insight_type": "TRAINING_OR_IMPROVEMENT",
                "title": "Corrective Action Hierarchy & Closure Follow-Through",
                "explanation": (
                    f"{actions_recorded_count}/{total} activities have recorded corrective actions "
                    f"({hierarchy_rate}% at Engineering/Substitution/Elimination tiers) and "
                    f"{verified_closures}/{total} ({verified_closure_rate}%) achieved HSE Manager verified closure."
                ),
                "supporting_activity_ids": action_ids,
                "confidence_level": "HIGH" if verified_closures > 0 else "MEDIUM",
                "limitations": "Unverified actions remain open until physically verified by an HSE Manager.",
            }
        )
    else:
        insights.append(
            {
                "insight_type": "IMPROVEMENT_OPPORTUNITY",
                "title": "Corrective Actions Pending Selection / Follow-Up",
                "explanation": (
                    f"None of the {total} recorded activities currently have a documented corrective action or Before/After follow-up."
                ),
                "supporting_activity_ids": [str(a.id) for a in activities[:10]],
                "confidence_level": "MEDIUM",
                "limitations": "Follow-up work may have occurred offline without being recorded in the platform.",
            }
        )

    return {
        "metrics": {
            "total_activities": total,
            "photo_analyses": sum(1 for a in activities if a.activity_type == Activity.ActivityType.PHOTO_ANALYSIS),
            "near_miss_reports": sum(1 for a in activities if a.activity_type == Activity.ActivityType.NEAR_MISS or a.is_near_miss),
            "before_after_submissions": sum(1 for a in activities if a.activity_type == Activity.ActivityType.BEFORE_AFTER),
            "corrective_actions_recorded": actions_recorded_count,
            "verified_closures": verified_closures,
            "distinct_hazard_categories": distinct_categories,
            "duplicate_media_count": len(duplicate_media_activity_ids),
            "post_closure_recurrences": len(post_closure_recurrence_ids),
            "completeness_rate": completeness_rate,
            "verified_closure_rate": verified_closure_rate,
            "hierarchy_engineering_plus_rate": hierarchy_rate,
            "category_breakdown": dict(category_counts),
        },
        "insights": insights,
    }
