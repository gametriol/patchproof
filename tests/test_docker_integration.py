from __future__ import annotations

from pathlib import Path

import pytest

from patchproof.verifier import verify_bundle

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.docker
@pytest.mark.parametrize("bundle_name", ["ttl-cache-bug", "cron-window-bug"])
def test_real_docker_verification(bundle_name: str) -> None:
    report = verify_bundle(EXAMPLES_DIR / bundle_name, runs=2)
    assert report.overall_passed is True, report.error_summary
