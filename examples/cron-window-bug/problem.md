# Problem: Overnight Midnight Rollover and Boundary Off-by-One in Schedule Windows

## Symptoms
1. When configuring an overnight maintenance window such as `start_hour=22, end_hour=2`, calling `next_window` after midnight (e.g. `01:00`) returns an inverted or future window instead of the active `[22:00 yesterday, 02:00 today)` interval.
2. Because intervals are half-open `[start_hour, end_hour)`, calling `next_window` at exactly `end_hour:00` should roll forward to the next day's window rather than returning the just-ended window.

## Expected Behavior
- Correctly resolve windows that cross midnight (`end_hour <= start_hour`) in the target timezone before converting to UTC.
- Treat `[start, end)` as half-open so `now_utc == end_utc` advances to the next window.
