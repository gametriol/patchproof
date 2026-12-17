from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from patchproof.cli import main
from patchproof.schema_validator import validate_manifest

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


def test_validate_example_bundles_cli() -> None:
    runner = CliRunner()
    for name in ("ttl-cache-bug", "cron-window-bug"):
        res = runner.invoke(main, ["validate", str(EXAMPLES_DIR / name)])
        assert res.exit_code == 0, res.output
        assert "[PASS]" in res.output


def test_missing_required_field_fails_schema(tmp_path: Path) -> None:
    (tmp_path / "task.json").write_text('{"task_id": "bad"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Schema error"):
        validate_manifest(tmp_path)


def test_overlap_fail_and_pass_tests_rejected(tmp_path: Path) -> None:
    (tmp_path / "repo").mkdir()
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    (tmp_path / "problem.md").write_text("# Problem\n", encoding="utf-8")
    (tmp_path / "tests.patch").write_text("diff --git a/x b/x\n", encoding="utf-8")
    (tmp_path / "gold.patch").write_text("diff --git a/x b/x\n", encoding="utf-8")
    (tmp_path / "task.json").write_text(
        """{
  "task_id": "overlap-test",
  "repo_path": "repo",
  "base_commit": "HEAD",
  "dockerfile": "Dockerfile",
  "test_command": "pytest -v",
  "fail_to_pass": ["tests/test_a.py::test_1"],
  "pass_to_pass": ["tests/test_a.py::test_1"],
  "tests_patch": "tests.patch",
  "gold_patch": "gold.patch",
  "timeout_seconds": 30
}""",
        encoding="utf-8",
    )
    _, errs = validate_manifest(tmp_path)
    assert any("both fail_to_pass and pass_to_pass" in e for e in errs)
