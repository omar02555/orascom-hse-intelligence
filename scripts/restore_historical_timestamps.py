"""Idempotent script to restore authentic historical created_at timestamps from local_dev.sqlite3."""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone
import os
import sqlite3
import sys
import uuid

import django


def _parse_dt(val: str) -> datetime:
    dt = datetime.fromisoformat(str(val))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=dt_timezone.utc)
    return dt


def main() -> None:
    sqlite_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "local_dev.sqlite3")
    if not os.path.exists(sqlite_path):
        print("local_dev.sqlite3 not found — skipping.")
        return

    django.setup()
    from apps.ai_analysis.models import AIAnalysis
    from apps.hazid.models import HazidHazard, HazidStudy
    from apps.observations.models import Activity, ActivityMedia

    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()

    targets = [
        ("observations_activity", Activity),
        ("observations_activitymedia", ActivityMedia),
        ("ai_analysis_aianalysis", AIAnalysis),
        ("hazid_hazidstudy", HazidStudy),
        ("hazid_hazidhazard", HazidHazard),
    ]
    for table, model in targets:
        rows = cur.execute(f"SELECT id, created_at FROM {table}").fetchall()
        updated = 0
        for raw_id, created_str in rows:
            if not raw_id or not created_str:
                continue
            uid = uuid.UUID(str(raw_id))
            dt = _parse_dt(created_str)
            cnt = model.objects.filter(pk=uid).update(created_at=dt)
            updated += cnt
        print(f"{table}: matched & updated {updated}/{len(rows)} rows")
    conn.close()


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
    main()
