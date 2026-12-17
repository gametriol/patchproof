#!/usr/bin/env python3
"""Reproducibly generate the two demo task bundles under examples/ using real git diffs."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

EXAMPLES_DIR = Path(__file__).resolve().parent

DOCKERFILE_TEMPLATE = """FROM python:3.12.8-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash verifier

WORKDIR /workspace
RUN pip install --no-cache-dir pytest==8.3.4

COPY repo/ /workspace/
RUN git init -q \
    && git config user.name verifier \
    && git config user.email verifier@patchproof.local \
    && git add . \
    && git commit -q -m "base" \
    && chown -R verifier:verifier /workspace

USER verifier
"""


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _build_bundle(
    task_id: str,
    base_files: dict[str, str],
    test_files: dict[str, str],
    gold_files: dict[str, str],
    problem_md: str,
    test_command: str,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
    timeout_seconds: int = 60,
) -> None:
    bundle_dir = EXAMPLES_DIR / task_id
    repo_out = bundle_dir / "repo"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        _git(work, "init", "-b", "main")
        _git(work, "config", "user.name", "PatchProof Builder")
        _git(work, "config", "user.email", "builder@patchproof.local")

        for rel, content in base_files.items():
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")

        _git(work, "add", ".")
        _git(work, "commit", "-m", f"Base commit for {task_id}")
        base_commit = _git(work, "rev-parse", "HEAD").strip()

        # Copy base repo without nested .git so parent repo commits all files cleanly
        shutil.copytree(work, repo_out, ignore=shutil.ignore_patterns(".git"))

        # Generate tests.patch
        for rel, content in test_files.items():
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
        _git(work, "add", ".")
        tests_patch = _git(work, "diff", "--cached")
        (bundle_dir / "tests.patch").write_text(tests_patch, encoding="utf-8", newline="\n")

        # Reset to base and generate gold.patch
        _git(work, "reset", "--hard", base_commit)
        for rel, content in gold_files.items():
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
        _git(work, "add", ".")
        gold_patch = _git(work, "diff", "--cached")
        (bundle_dir / "gold.patch").write_text(gold_patch, encoding="utf-8", newline="\n")

    (bundle_dir / "problem.md").write_text(problem_md, encoding="utf-8", newline="\n")
    (bundle_dir / "Dockerfile").write_text(DOCKERFILE_TEMPLATE, encoding="utf-8", newline="\n")

    manifest = {
        "task_id": task_id,
        "repo_path": "repo",
        "base_commit": "HEAD",
        "dockerfile": "Dockerfile",
        "test_command": test_command,
        "fail_to_pass": fail_to_pass,
        "pass_to_pass": pass_to_pass,
        "tests_patch": "tests.patch",
        "gold_patch": "gold.patch",
        "timeout_seconds": timeout_seconds,
        "memory_limit": "512m",
        "cpu_limit": "1.0",
    }
    (bundle_dir / "task.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def create_ttl_cache_bundle() -> None:
    base_files = {
        "ttlcache/__init__.py": "from .cache import TTLCache\nfrom .clock import Clock, SystemClock\n\n__all__ = [\"TTLCache\", \"Clock\", \"SystemClock\"]\n",
        "ttlcache/clock.py": (
            "from __future__ import annotations\n"
            "import time\n\n"
            "class Clock:\n"
            "    def now(self) -> float:\n"
            "        raise NotImplementedError\n\n"
            "class SystemClock(Clock):\n"
            "    def now(self) -> float:\n"
            "        return time.monotonic()\n"
        ),
        "ttlcache/cache.py": (
            "from __future__ import annotations\n"
            "from collections import OrderedDict\n"
            "from dataclasses import dataclass\n"
            "from typing import Generic, TypeVar\n"
            "from .clock import Clock, SystemClock\n\n"
            "K = TypeVar(\"K\")\n"
            "V = TypeVar(\"V\")\n\n"
            "@dataclass\n"
            "class _Entry(Generic[V]):\n"
            "    value: V\n"
            "    expires_at: float\n\n"
            "class TTLCache(Generic[K, V]):\n"
            "    def __init__(self, maxsize: int, ttl_seconds: float, clock: Clock | None = None) -> None:\n"
            "        if maxsize <= 0:\n"
            "            raise ValueError(\"maxsize must be positive\")\n"
            "        if ttl_seconds <= 0:\n"
            "            raise ValueError(\"ttl_seconds must be positive\")\n"
            "        self._maxsize = maxsize\n"
            "        self._ttl = ttl_seconds\n"
            "        self._clock = clock or SystemClock()\n"
            "        self._items: OrderedDict[K, _Entry[V]] = OrderedDict()\n\n"
            "    def get(self, key: K, default: V | None = None) -> V | None:\n"
            "        entry = self._items.get(key)\n"
            "        if entry is None:\n"
            "            return default\n"
            "        now = self._clock.now()\n"
            "        # BUG: strict '>' allows returning entry at exact expiry boundary\n"
            "        if now > entry.expires_at:\n"
            "            del self._items[key]\n"
            "            return default\n"
            "        self._items.move_to_end(key)\n"
            "        return entry.value\n\n"
            "    def put(self, key: K, value: V) -> None:\n"
            "        now = self._clock.now()\n"
            "        if key in self._items:\n"
            "            self._items.move_to_end(key)\n"
            "        self._items[key] = _Entry(value=value, expires_at=now + self._ttl)\n"
            "        # BUG: does not purge expired entries before evicting live LRU entries\n"
            "        while len(self._items) > self._maxsize:\n"
            "            self._items.popitem(last=False)\n\n"
            "    def __len__(self) -> int:\n"
            "        return len(self._items)\n"
        ),
        "tests/test_basic.py": (
            "from ttlcache import TTLCache\n"
            "from ttlcache.clock import Clock\n\n"
            "class FakeClock(Clock):\n"
            "    def __init__(self, t: float = 0.0) -> None:\n"
            "        self.t = t\n"
            "    def now(self) -> float:\n"
            "        return self.t\n\n"
            "def test_basic_put_get() -> None:\n"
            "    c: TTLCache[str, int] = TTLCache(maxsize=2, ttl_seconds=10.0, clock=FakeClock(0.0))\n"
            "    c.put(\"a\", 1)\n"
            "    assert c.get(\"a\") == 1\n\n"
            "def test_lru_eviction_when_all_fresh() -> None:\n"
            "    c: TTLCache[str, int] = TTLCache(maxsize=2, ttl_seconds=10.0, clock=FakeClock(0.0))\n"
            "    c.put(\"a\", 1)\n"
            "    c.put(\"b\", 2)\n"
            "    assert c.get(\"a\") == 1\n"
            "    c.put(\"c\", 3)\n"
            "    assert c.get(\"b\") is None\n"
            "    assert c.get(\"a\") == 1\n"
            "    assert c.get(\"c\") == 3\n"
        ),
    }

    test_files = {
        "tests/test_ttl_edge_cases.py": (
            "from ttlcache import TTLCache\n"
            "from ttlcache.clock import Clock\n\n"
            "class FakeClock(Clock):\n"
            "    def __init__(self, t: float = 0.0) -> None:\n"
            "        self.t = t\n"
            "    def now(self) -> float:\n"
            "        return self.t\n\n"
            "def test_exact_boundary_expiration() -> None:\n"
            "    clk = FakeClock(100.0)\n"
            "    c: TTLCache[str, str] = TTLCache(maxsize=2, ttl_seconds=5.0, clock=clk)\n"
            "    c.put(\"k\", \"v\")\n"
            "    clk.t = 105.0\n"
            "    assert c.get(\"k\") is None\n\n"
            "def test_expired_entries_do_not_evict_fresh_entries() -> None:\n"
            "    clk = FakeClock(0.0)\n"
            "    c: TTLCache[str, int] = TTLCache(maxsize=2, ttl_seconds=5.0, clock=clk)\n"
            "    c.put(\"old\", 1)\n"
            "    clk.t = 5.0\n"
            "    c.put(\"fresh1\", 2)\n"
            "    c.put(\"fresh2\", 3)\n"
            "    assert c.get(\"fresh1\") == 2\n"
            "    assert c.get(\"fresh2\") == 3\n"
            "    assert len(c) == 2\n"
        ),
    }

    gold_cache = (
        "from __future__ import annotations\n"
        "from collections import OrderedDict\n"
        "from dataclasses import dataclass\n"
        "from typing import Generic, TypeVar\n"
        "from .clock import Clock, SystemClock\n\n"
        "K = TypeVar(\"K\")\n"
        "V = TypeVar(\"V\")\n\n"
        "@dataclass\n"
        "class _Entry(Generic[V]):\n"
        "    value: V\n"
        "    expires_at: float\n\n"
        "class TTLCache(Generic[K, V]):\n"
        "    def __init__(self, maxsize: int, ttl_seconds: float, clock: Clock | None = None) -> None:\n"
        "        if maxsize <= 0:\n"
        "            raise ValueError(\"maxsize must be positive\")\n"
        "        if ttl_seconds <= 0:\n"
        "            raise ValueError(\"ttl_seconds must be positive\")\n"
        "        self._maxsize = maxsize\n"
        "        self._ttl = ttl_seconds\n"
        "        self._clock = clock or SystemClock()\n"
        "        self._items: OrderedDict[K, _Entry[V]] = OrderedDict()\n\n"
        "    def _purge_expired(self, now: float) -> None:\n"
        "        expired_keys = [k for k, v in self._items.items() if now >= v.expires_at]\n"
        "        for k in expired_keys:\n"
        "            del self._items[k]\n\n"
        "    def get(self, key: K, default: V | None = None) -> V | None:\n"
        "        entry = self._items.get(key)\n"
        "        if entry is None:\n"
        "            return default\n"
        "        now = self._clock.now()\n"
        "        if now >= entry.expires_at:\n"
        "            del self._items[key]\n"
        "            return default\n"
        "        self._items.move_to_end(key)\n"
        "        return entry.value\n\n"
        "    def put(self, key: K, value: V) -> None:\n"
        "        now = self._clock.now()\n"
        "        self._purge_expired(now)\n"
        "        if key in self._items:\n"
        "            self._items.move_to_end(key)\n"
        "        self._items[key] = _Entry(value=value, expires_at=now + self._ttl)\n"
        "        while len(self._items) > self._maxsize:\n"
        "            self._items.popitem(last=False)\n\n"
        "    def __len__(self) -> int:\n"
        "        self._purge_expired(self._clock.now())\n"
        "        return len(self._items)\n"
    )

    problem_md = (
        "# Problem: Stale TTL Cache Entries Consume Capacity and Leak Past Expiry\n\n"
        "## Symptoms\n"
        "Users of `TTLCache` report two related issues in production:\n"
        "1. When `clock.now()` equals `created_at + ttl_seconds` exactly, `get(key)` still returns the cached value instead of treating it as expired.\n"
        "2. When expired entries remain in the cache and new keys are inserted, `put()` evicts still-valid entries to stay under `maxsize` instead of reclaiming expired slots first, and `len(cache)` continues counting expired entries.\n\n"
        "## Expected Behavior\n"
        "- An entry inserted at time `t` with `ttl_seconds` must be considered expired for all `now >= t + ttl_seconds`.\n"
        "- Inserting new keys must not evict live entries while expired entries are occupying capacity.\n"
        "- `len(cache)` should reflect only non-expired entries at the current clock time.\n"
    )

    _build_bundle(
        task_id="ttl-cache-bug",
        base_files=base_files,
        test_files=test_files,
        gold_files={"ttlcache/cache.py": gold_cache},
        problem_md=problem_md,
        test_command="pytest -v",
        fail_to_pass=[
            "tests/test_ttl_edge_cases.py::test_exact_boundary_expiration",
            "tests/test_ttl_edge_cases.py::test_expired_entries_do_not_evict_fresh_entries",
        ],
        pass_to_pass=[
            "tests/test_basic.py::test_basic_put_get",
            "tests/test_basic.py::test_lru_eviction_when_all_fresh",
        ],
    )


def create_cron_window_bundle() -> None:
    base_files = {
        "cronwin/__init__.py": "from .window import TimeWindow, next_window\n\n__all__ = [\"TimeWindow\", \"next_window\"]\n",
        "cronwin/tz.py": (
            "from __future__ import annotations\n"
            "from datetime import datetime, timezone\n"
            "from zoneinfo import ZoneInfo\n\n"
            "def to_utc(dt: datetime) -> datetime:\n"
            "    if dt.tzinfo is None:\n"
            "        raise ValueError(\"naive datetime not allowed\")\n"
            "    return dt.astimezone(timezone.utc)\n\n"
            "def resolve_zone(name: str) -> ZoneInfo:\n"
            "    return ZoneInfo(name)\n"
        ),
        "cronwin/window.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "from datetime import datetime, time, timedelta\n"
            "from .tz import resolve_zone, to_utc\n\n"
            "@dataclass(frozen=True)\n"
            "class TimeWindow:\n"
            "    start_utc: datetime\n"
            "    end_utc: datetime\n\n"
            "def next_window(\n"
            "    now_utc: datetime,\n"
            "    tz_name: str,\n"
            "    start_hour: int,\n"
            "    end_hour: int,\n"
            ") -> TimeWindow:\n"
            "    \"\"\"Return the current or next daily [start_hour, end_hour) window in UTC.\"\"\"\n"
            "    now_utc = to_utc(now_utc)\n"
            "    zone = resolve_zone(tz_name)\n"
            "    local_now = now_utc.astimezone(zone)\n"
            "    local_date = local_now.date()\n\n"
            "    # BUG: fails to handle overnight windows (start_hour > end_hour) and\n"
            "    # uses '>' instead of '>=' on end boundary, plus ignores local->UTC fold/DST\n"
            "    start_local = datetime.combine(local_date, time(start_hour, 0), tzinfo=zone)\n"
            "    end_local = datetime.combine(local_date, time(end_hour, 0), tzinfo=zone)\n"
            "    if local_now > end_local:\n"
            "        start_local += timedelta(days=1)\n"
            "        end_local += timedelta(days=1)\n"
            "    return TimeWindow(start_utc=to_utc(start_local), end_utc=to_utc(end_local))\n"
        ),
        "tests/test_daytime.py": (
            "from datetime import datetime, timezone\n"
            "from cronwin import next_window\n\n"
            "def test_same_day_utc_window() -> None:\n"
            "    now = datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc)\n"
            "    w = next_window(now, \"UTC\", 9, 17)\n"
            "    assert w.start_utc == datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc)\n"
            "    assert w.end_utc == datetime(2026, 5, 10, 17, 0, tzinfo=timezone.utc)\n\n"
            "def test_after_window_advances_to_next_day() -> None:\n"
            "    now = datetime(2026, 5, 10, 18, 0, tzinfo=timezone.utc)\n"
            "    w = next_window(now, \"UTC\", 9, 17)\n"
            "    assert w.start_utc == datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)\n"
            "    assert w.end_utc == datetime(2026, 5, 11, 17, 0, tzinfo=timezone.utc)\n"
        ),
    }

    test_files = {
        "tests/test_midnight_and_dst.py": (
            "from datetime import datetime, timezone\n"
            "from cronwin import next_window\n\n"
            "def test_overnight_window_currently_active_after_midnight() -> None:\n"
            "    # Window 22:00 -> 02:00 UTC; at 01:00 UTC on May 11 we are still inside May 10's window\n"
            "    now = datetime(2026, 5, 11, 1, 0, tzinfo=timezone.utc)\n"
            "    w = next_window(now, \"UTC\", 22, 2)\n"
            "    assert w.start_utc == datetime(2026, 5, 10, 22, 0, tzinfo=timezone.utc)\n"
            "    assert w.end_utc == datetime(2026, 5, 11, 2, 0, tzinfo=timezone.utc)\n\n"
            "def test_half_open_end_boundary_advances_to_next_day() -> None:\n"
            "    # Window [09:00, 17:00) at exactly 17:00 must advance to tomorrow\n"
            "    now = datetime(2026, 5, 10, 17, 0, tzinfo=timezone.utc)\n"
            "    w = next_window(now, \"UTC\", 9, 17)\n"
            "    assert w.start_utc == datetime(2026, 5, 11, 9, 0, tzinfo=timezone.utc)\n"
            "    assert w.end_utc == datetime(2026, 5, 11, 17, 0, tzinfo=timezone.utc)\n"
        ),
    }

    gold_window = (
        "from __future__ import annotations\n"
        "from dataclasses import dataclass\n"
        "from datetime import datetime, time, timedelta\n"
        "from .tz import resolve_zone, to_utc\n\n"
        "@dataclass(frozen=True)\n"
        "class TimeWindow:\n"
        "    start_utc: datetime\n"
        "    end_utc: datetime\n\n"
        "def next_window(\n"
        "    now_utc: datetime,\n"
        "    tz_name: str,\n"
        "    start_hour: int,\n"
        "    end_hour: int,\n"
        ") -> TimeWindow:\n"
        "    \"\"\"Return the current or next daily [start_hour, end_hour) window in UTC.\"\"\"\n"
        "    now_utc = to_utc(now_utc)\n"
        "    zone = resolve_zone(tz_name)\n"
        "    local_now = now_utc.astimezone(zone)\n"
        "    base_date = local_now.date()\n"
        "    overnight = end_hour <= start_hour\n\n"
        "    for day_offset in (-1, 0, 1):\n"
        "        start_date = base_date + timedelta(days=day_offset)\n"
        "        end_date = start_date + timedelta(days=1 if overnight else 0)\n"
        "        start_utc = to_utc(datetime.combine(start_date, time(start_hour, 0), tzinfo=zone))\n"
        "        end_utc = to_utc(datetime.combine(end_date, time(end_hour, 0), tzinfo=zone))\n"
        "        if now_utc < end_utc:\n"
        "            return TimeWindow(start_utc=start_utc, end_utc=end_utc)\n\n"
        "    raise RuntimeError(\"Unable to compute next schedule window\")\n"
    )

    problem_md = (
        "# Problem: Overnight Midnight Rollover and Boundary Off-by-One in Schedule Windows\n\n"
        "## Symptoms\n"
        "1. When configuring an overnight maintenance window such as `start_hour=22, end_hour=2`, calling `next_window` after midnight (e.g. `01:00`) returns an inverted or future window instead of the active `[22:00 yesterday, 02:00 today)` interval.\n"
        "2. Because intervals are half-open `[start_hour, end_hour)`, calling `next_window` at exactly `end_hour:00` should roll forward to the next day's window rather than returning the just-ended window.\n\n"
        "## Expected Behavior\n"
        "- Correctly resolve windows that cross midnight (`end_hour <= start_hour`) in the target timezone before converting to UTC.\n"
        "- Treat `[start, end)` as half-open so `now_utc == end_utc` advances to the next window.\n"
    )

    _build_bundle(
        task_id="cron-window-bug",
        base_files=base_files,
        test_files=test_files,
        gold_files={"cronwin/window.py": gold_window},
        problem_md=problem_md,
        test_command="pytest -v",
        fail_to_pass=[
            "tests/test_midnight_and_dst.py::test_overnight_window_currently_active_after_midnight",
            "tests/test_midnight_and_dst.py::test_half_open_end_boundary_advances_to_next_day",
        ],
        pass_to_pass=[
            "tests/test_daytime.py::test_same_day_utc_window",
            "tests/test_daytime.py::test_after_window_advances_to_next_day",
        ],
    )


if __name__ == "__main__":
    create_ttl_cache_bundle()
    create_cron_window_bundle()
    print("Generated ttl-cache-bug and cron-window-bug bundles.")
