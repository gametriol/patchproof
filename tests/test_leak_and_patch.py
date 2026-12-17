from __future__ import annotations

from patchproof.leak_detector import detect_solution_leaks
from patchproof.patch_utils import validate_git_patch

SAMPLE_GOLD_PATCH = """diff --git a/pkg/mod.py b/pkg/mod.py
index 1111111..2222222 100644
--- a/pkg/mod.py
+++ b/pkg/mod.py
@@ -10,2 +10,3 @@ def check():
-    return now > deadline
+    expired_keys = [k for k, v in items.items() if now >= v.expires_at]
+    return now >= deadline
"""


def test_valid_git_patch_parses() -> None:
    res = validate_git_patch(SAMPLE_GOLD_PATCH, "gold.patch")
    assert res.valid is True
    assert res.files_touched == ["pkg/mod.py"]
    assert len(res.added_lines) == 2


def test_invalid_git_patch_rejected() -> None:
    res = validate_git_patch("not a diff at all", "broken.patch")
    assert res.valid is False
    assert res.errors


def test_leak_detector_catches_filename_and_code() -> None:
    problem = (
        "# Problem\n"
        "Apply gold.patch or write:\n"
        "expired_keys = [k for k, v in items.items() if now >= v.expires_at]\n"
    )
    findings = detect_solution_leaks(problem, SAMPLE_GOLD_PATCH)
    assert len(findings) == 2


def test_leak_detector_allows_clean_problem_md() -> None:
    problem = "# Problem\nEntries should expire when current time reaches TTL.\n"
    findings = detect_solution_leaks(problem, SAMPLE_GOLD_PATCH)
    assert findings == []
