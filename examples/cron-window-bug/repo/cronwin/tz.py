from __future__ import annotations
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("naive datetime not allowed")
    return dt.astimezone(timezone.utc)

def resolve_zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)
