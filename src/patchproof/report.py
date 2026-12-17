from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# Matches pytest verbose lines such as:
#   tests/test_cache.py::test_expiry_eviction PASSED
#   tests/test_cache.py::TestCache::test_ttl FAILED
_PYTEST_LINE_RE = re.compile(
    r"^([^\s]+::[^\s]+)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b"
)


@dataclass
class StageResult:
    stage: str
    passed: bool
    exit_code: int
    duration_seconds: float
    test_results: dict[str, str] = field(default_factory=dict)
    error_reason: str = ""
    stdout_tail: str = ""


@dataclass
class VerificationReport:
    task_id: str
    overall_passed: bool
    stages: list[StageResult] = field(default_factory=list)
    determinism_runs: int = 2
    error_summary: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "overall_passed": self.overall_passed,
            "determinism_runs": self.determinism_runs,
            "error_summary": self.error_summary,
            "stages": [asdict(s) for s in self.stages],
        }

    def write_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")


def parse_pytest_output(stdout: str) -> dict[str, str]:
    """Parse per-test outcomes from `pytest -v` stdout."""
    results: dict[str, str] = {}
    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        m = _PYTEST_LINE_RE.match(line)
        if m:
            test_id, status = m.group(1), m.group(2)
            results[test_id] = status
    return results


def parse_junit_xml(xml_text: str) -> dict[str, str]:
    """Parse per-test outcomes from a JUnit XML report."""
    results: dict[str, str] = {}
    root = ET.fromstring(xml_text)
    for tc in root.iter("testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        test_id = f"{classname}::{name}" if classname else name
        if tc.find("failure") is not None:
            results[test_id] = "FAILED"
        elif tc.find("error") is not None:
            results[test_id] = "ERROR"
        elif tc.find("skipped") is not None:
            results[test_id] = "SKIPPED"
        else:
            results[test_id] = "PASSED"
    return results
