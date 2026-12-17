from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from patchproof.leak_detector import detect_solution_leaks
from patchproof.patch_utils import validate_git_patch
from patchproof.schema_validator import validate_manifest
from patchproof.verifier import verify_bundle


@click.group()
def main() -> None:
    """patchproof: Validate and verify reproducible coding-task bundles."""


@main.command()
@click.argument("bundle_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
def validate(bundle_dir: Path) -> None:
    """Validate task schema, required files, patch syntax, and solution-leak rules."""
    errors: list[str] = []
    try:
        manifest, manifest_errors = validate_manifest(bundle_dir)
        errors.extend(manifest_errors)
    except (FileNotFoundError, ValueError) as exc:
        click.echo(f"[FAIL] {exc}", err=True)
        sys.exit(1)

    if not errors:
        tests_patch_text = (bundle_dir / manifest.tests_patch).read_text(encoding="utf-8")
        gold_patch_text = (bundle_dir / manifest.gold_patch).read_text(encoding="utf-8")
        problem_text = (bundle_dir / "problem.md").read_text(encoding="utf-8")

        t_res = validate_git_patch(tests_patch_text, manifest.tests_patch)
        g_res = validate_git_patch(gold_patch_text, manifest.gold_patch)
        errors.extend(t_res.errors)
        errors.extend(g_res.errors)
        errors.extend(
            detect_solution_leaks(problem_text, gold_patch_text, manifest.gold_patch)
        )

    if errors:
        for err in errors:
            click.echo(f"[FAIL] {err}", err=True)
        sys.exit(1)

    click.echo(f"[PASS] Bundle '{manifest.task_id}' is valid.")


@main.command()
@click.argument("bundle_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--runs", default=2, show_default=True, type=click.IntRange(min=1, max=10))
@click.option("--out", "out_path", default=None, type=click.Path(dir_okay=False, path_type=Path))
def verify(bundle_dir: Path, runs: int, out_path: Path | None) -> None:
    """Run the 3-stage Docker verification pipeline on a task bundle."""
    try:
        report = verify_bundle(bundle_dir, runs=runs)
    except Exception as exc:
        click.echo(f"[ERROR] {exc}", err=True)
        sys.exit(1)

    if out_path is not None:
        report.write_json(out_path)
        click.echo(f"Report written to {out_path}")
    else:
        click.echo(json.dumps(report.to_dict(), indent=2))

    if not report.overall_passed:
        for msg in report.error_summary:
            click.echo(f"[FAIL] {msg}", err=True)
        sys.exit(1)

    click.echo(f"[PASS] Task '{report.task_id}' passed all verification stages.")


if __name__ == "__main__":
    main()
