from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from patchproof.docker_runner import CommandResult, DockerRunner
from patchproof.report import StageResult, VerificationReport, parse_pytest_output
from patchproof.schema_validator import TaskManifest, validate_manifest


def _tail(text: str, max_lines: int = 30) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-max_lines:])


def _stage_shell_cmd(manifest: TaskManifest, apply_gold: bool) -> str:
    cmds = [
        "rm -rf /tmp/work && cp -r /workspace /tmp/work && cd /tmp/work",
        f"git checkout -q {manifest.base_commit} 2>/dev/null || true",
        "git apply /patches/tests.patch",
    ]
    if apply_gold:
        cmds.append("git apply /patches/gold.patch")
    cmds.append(manifest.test_command)
    return " && ".join(cmds)


def _evaluate_base_stage(
    manifest: TaskManifest, res: CommandResult
) -> StageResult:
    parsed = parse_pytest_output(res.stdout + "\n" + res.stderr)
    reasons: list[str] = []

    if res.timed_out:
        reasons.append(f"Timed out after {manifest.timeout_seconds}s")

    for tid in manifest.fail_to_pass:
        status = parsed.get(tid)
        if status not in ("FAILED", "ERROR"):
            reasons.append(
                f"Expected fail_to_pass test '{tid}' to FAIL on base+tests, got '{status or 'MISSING'}'"
            )

    for tid in manifest.pass_to_pass:
        status = parsed.get(tid)
        if status != "PASSED":
            reasons.append(
                f"Expected pass_to_pass regression test '{tid}' to PASS on base+tests, got '{status or 'MISSING'}'"
            )

    if res.exit_code == 0:
        reasons.append("Base + tests.patch exited 0, expected non-zero due to fail_to_pass failures")

    return StageResult(
        stage="base_plus_tests",
        passed=len(reasons) == 0,
        exit_code=res.exit_code,
        duration_seconds=res.duration_seconds,
        test_results=parsed,
        error_reason="; ".join(reasons),
        stdout_tail=_tail(res.stdout + "\n" + res.stderr),
    )


def _evaluate_gold_stage(
    stage_name: str, manifest: TaskManifest, res: CommandResult
) -> StageResult:
    parsed = parse_pytest_output(res.stdout + "\n" + res.stderr)
    reasons: list[str] = []

    if res.timed_out:
        reasons.append(f"Timed out after {manifest.timeout_seconds}s")
    if res.exit_code != 0:
        reasons.append(f"Expected exit code 0 on gold patch, got {res.exit_code}")

    for tid in manifest.fail_to_pass + manifest.pass_to_pass:
        status = parsed.get(tid)
        if status != "PASSED":
            reasons.append(f"Expected '{tid}' to PASS on gold patch, got '{status or 'MISSING'}'")

    return StageResult(
        stage=stage_name,
        passed=len(reasons) == 0,
        exit_code=res.exit_code,
        duration_seconds=res.duration_seconds,
        test_results=parsed,
        error_reason="; ".join(reasons),
        stdout_tail=_tail(res.stdout + "\n" + res.stderr),
    )


def verify_bundle(
    bundle_dir: Path,
    *,
    runs: int = 2,
    runner: DockerRunner | None = None,
) -> VerificationReport:
    manifest, val_errors = validate_manifest(bundle_dir)
    if val_errors:
        raise ValueError("Manifest validation failed:\n" + "\n".join(val_errors))

    docker = runner or DockerRunner()
    image_tag = f"patchproof-{manifest.task_id}:verify"
    report = VerificationReport(task_id=manifest.task_id, overall_passed=False, determinism_runs=runs)

    build_res = docker.build_image(
        bundle_dir, bundle_dir / manifest.dockerfile, image_tag
    )
    if build_res.exit_code != 0:
        report.stages.append(
            StageResult(
                stage="docker_build",
                passed=False,
                exit_code=build_res.exit_code,
                duration_seconds=build_res.duration_seconds,
                error_reason="Docker build failed",
                stdout_tail=_tail(build_res.stdout + "\n" + build_res.stderr),
            )
        )
        report.error_summary.append("Docker build failed")
        return report

    with tempfile.TemporaryDirectory() as tmp_dir:
        patch_dir = Path(tmp_dir)
        shutil.copy2(bundle_dir / manifest.tests_patch, patch_dir / "tests.patch")
        shutil.copy2(bundle_dir / manifest.gold_patch, patch_dir / "gold.patch")
        mounts = [(patch_dir, "/patches", True)]

        # Stage 1: Base + tests.patch
        base_res = docker.run_container(
            image_tag,
            _stage_shell_cmd(manifest, apply_gold=False),
            timeout_seconds=manifest.timeout_seconds,
            memory_limit=manifest.memory_limit,
            cpu_limit=manifest.cpu_limit,
            mounts=mounts,
        )
        s1 = _evaluate_base_stage(manifest, base_res)
        report.stages.append(s1)
        if not s1.passed:
            report.error_summary.append(f"Stage 1 (base_plus_tests) failed: {s1.error_reason}")

        # Stage 2: Base + tests.patch + gold.patch
        gold_res = docker.run_container(
            image_tag,
            _stage_shell_cmd(manifest, apply_gold=True),
            timeout_seconds=manifest.timeout_seconds,
            memory_limit=manifest.memory_limit,
            cpu_limit=manifest.cpu_limit,
            mounts=mounts,
        )
        s2 = _evaluate_gold_stage("gold_patch_run_1", manifest, gold_res)
        report.stages.append(s2)
        if not s2.passed:
            report.error_summary.append(f"Stage 2 (gold_patch_run_1) failed: {s2.error_reason}")

        # Stage 3: Determinism check (repeat up to `runs` total)
        for run_idx in range(2, max(2, runs) + 1):
            det_res = docker.run_container(
                image_tag,
                _stage_shell_cmd(manifest, apply_gold=True),
                timeout_seconds=manifest.timeout_seconds,
                memory_limit=manifest.memory_limit,
                cpu_limit=manifest.cpu_limit,
                mounts=mounts,
            )
            sd = _evaluate_gold_stage(f"determinism_run_{run_idx}", manifest, det_res)
            if sd.exit_code != s2.exit_code or sd.test_results != s2.test_results:
                sd.passed = False
                mismatch = (
                    f"Determinism mismatch vs run 1 "
                    f"(exit {sd.exit_code} vs {s2.exit_code})"
                )
                sd.error_reason = (sd.error_reason + "; " + mismatch).strip("; ")
            report.stages.append(sd)
            if not sd.passed:
                report.error_summary.append(
                    f"Stage 3 ({sd.stage}) failed: {sd.error_reason}"
                )

    report.overall_passed = all(s.passed for s in report.stages)
    return report
