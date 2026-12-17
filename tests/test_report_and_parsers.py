from __future__ import annotations

import json
from pathlib import Path

from patchproof.report import (
    StageResult,
    VerificationReport,
    parse_junit_xml,
    parse_pytest_output,
)


def test_parse_pytest_output() -> None:
    stdout = """
============================= test session starts ==============================
tests/test_basic.py::test_a PASSED                                       [ 50%]
tests/test_edge.py::test_b FAILED                                        [100%]
"""
    parsed = parse_pytest_output(stdout)
    assert parsed == {
        "tests/test_basic.py::test_a": "PASSED",
        "tests/test_edge.py::test_b": "FAILED",
    }


def test_parse_junit_xml() -> None:
    xml = """<?xml version="1.0" encoding="utf-8"?>
<testsuite tests="3" failures="1" errors="0" skipped="1">
  <testcase classname="pkg.test_a" name="test_ok" time="0.01"/>
  <testcase classname="pkg.test_a" name="test_fail" time="0.02">
    <failure message="boom">assert False</failure>
  </testcase>
  <testcase classname="pkg.test_a" name="test_skip" time="0.00">
    <skipped message="skip"/>
  </testcase>
</testsuite>"""
    parsed = parse_junit_xml(xml)
    assert parsed == {
        "pkg.test_a::test_ok": "PASSED",
        "pkg.test_a::test_fail": "FAILED",
        "pkg.test_a::test_skip": "SKIPPED",
    }


def test_report_writes_json(tmp_path: Path) -> None:
    rep = VerificationReport(
        task_id="demo-task",
        overall_passed=True,
        stages=[
            StageResult(
                stage="base_plus_tests",
                passed=True,
                exit_code=1,
                duration_seconds=0.42,
                test_results={"t1": "FAILED"},
            )
        ],
        determinism_runs=2,
    )
    out = tmp_path / "report.json"
    rep.write_json(out)
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["task_id"] == "demo-task"
    assert loaded["overall_passed"] is True
    assert loaded["stages"][0]["stage"] == "base_plus_tests"
