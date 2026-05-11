"""Lambda handler — compute yesterday's date range in JST as Unix timestamps."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

JST = timezone(timedelta(hours=9))


def handler(event: dict[str, Any], context: Any) -> dict[str, str]:
    now_jst = datetime.now(JST)
    yesterday = now_jst.date() - timedelta(days=1)

    start = datetime.combine(yesterday, datetime.min.time()).replace(tzinfo=JST)
    end = start + timedelta(days=1)

    return {
        "date": str(yesterday),
        "start": str(int(start.astimezone(timezone.utc).timestamp())),
        "end": str(int(end.astimezone(timezone.utc).timestamp())),
    }
