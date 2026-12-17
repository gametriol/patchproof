from __future__ import annotations

from pathlib import Path

from patchproof.docker_runner import CommandResult
from patchproof.verifier import verify_bundle

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


class _FakeDockerRunner:
    def __init__(self, *, nondeterministic: bool = False) -> None:
        self.calls = 0
        self.nondeterministic = nondeterministic

    def build_image(self, context_dir: Path, dockerfile: Path, tag: str) -> CommandResult:
        return CommandResult(exit_code=0, stdout="built", stderr="", duration_seconds=0.1)

    def run_container(self, image_tag: str, shell_command: str, **kwargs) -> CommandResult:
        self.calls += 1
        if self.calls == 1:
            # Base + tests.patch: fail_to_pass fails, pass_to_pass passes
            out = (
                "tests/test_ttl_edge_cases.py::test_exact_boundary_expiration FAILED\n"
                "tests/test_ttl_edge_cases.py::test_expired_entries_do_not_evict_fresh_entries FAILED\n"
                "tests/test_basic.py::test_basic_put_get PASSED\n"
                "tests/test_basic.py::test_lru_eviction_when_all_fresh PASSED\n"
            )
            return CommandResult(exit_code=1, stdout=out, stderr="", duration_seconds=0.2)

        if self.nondeterministic and self.calls == 3:
            out = (
                "tests/test_ttl_edge_cases.py::test_exact_boundary_expiration FAILED\n"
                "tests/test_ttl_edge_cases.py::test_expired_entries_do_not_evict_fresh_entries PASSED\n"
                "tests/test_basic.py::test_basic_put_get PASSED\n"
                "tests/test_basic.py::test_lru_eviction_when_all_fresh PASSED\n"
            )
            return CommandResult(exit_code=1, stdout=out, stderr="", duration_seconds=0.2)

        out = (
            "tests/test_ttl_edge_cases.py::test_exact_boundary_expiration PASSED\n"
            "tests/test_ttl_edge_cases.py::test_expired_entries_do_not_evict_fresh_entries PASSED\n"
            "tests/test_basic.py::test_basic_put_get PASSED\n"
            "tests/test_basic.py::test_lru_eviction_when_all_fresh PASSED\n"
        )
        return CommandResult(exit_code=0, stdout=out, stderr="", duration_seconds=0.2)


def test_verify_bundle_all_stages_pass() -> None:
    report = verify_bundle(
        EXAMPLES_DIR / "ttl-cache-bug",
        runs=2,
        runner=_FakeDockerRunner(),  # type: ignore[arg-type]
    )
    assert report.overall_passed is True
    assert [s.stage for s in report.stages] == [
        "base_plus_tests",
        "gold_patch_run_1",
        "determinism_run_2",
    ]


def test_verify_bundle_flags_nondeterminism() -> None:
    report = verify_bundle(
        EXAMPLES_DIR / "ttl-cache-bug",
        runs=2,
        runner=_FakeDockerRunner(nondeterministic=True),  # type: ignore[arg-type]
    )
    assert report.overall_passed is False
    assert any("Determinism mismatch" in msg for msg in report.error_summary)
