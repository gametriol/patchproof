from datetime import datetime, timezone
from cronwin import next_window

def test_same_day_utc_window() -> None:
    now = datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc)
    w = next_window(now, "UTC", 9, 17)
    assert w.start_utc == datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc)
    assert w.end_utc == datetime(2026, 5, 10, 17, 0, tzinfo=timezone.utc)

def test_after_window_advances_to_next_day() -> None:
    now = datetime(2026, 5, 10, 18, 0, tzinfo=timezone.utc)
    w = next_window(now, "UTC", 9, 17)
    assert w.start_utc == datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)
    assert w.end_utc == datetime(2026, 5, 11, 17, 0, tzinfo=timezone.utc)
