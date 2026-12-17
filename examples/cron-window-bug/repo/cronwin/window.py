from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from .tz import resolve_zone, to_utc

@dataclass(frozen=True)
class TimeWindow:
    start_utc: datetime
    end_utc: datetime

def next_window(
    now_utc: datetime,
    tz_name: str,
    start_hour: int,
    end_hour: int,
) -> TimeWindow:
    """Return the current or next daily [start_hour, end_hour) window in UTC."""
    now_utc = to_utc(now_utc)
    zone = resolve_zone(tz_name)
    local_now = now_utc.astimezone(zone)
    local_date = local_now.date()

    # BUG: fails to handle overnight windows (start_hour > end_hour) and
    # uses '>' instead of '>=' on end boundary, plus ignores local->UTC fold/DST
    start_local = datetime.combine(local_date, time(start_hour, 0), tzinfo=zone)
    end_local = datetime.combine(local_date, time(end_hour, 0), tzinfo=zone)
    if local_now > end_local:
        start_local += timedelta(days=1)
        end_local += timedelta(days=1)
    return TimeWindow(start_utc=to_utc(start_local), end_utc=to_utc(end_local))
