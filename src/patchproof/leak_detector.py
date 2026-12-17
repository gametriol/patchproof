from __future__ import annotations

import re

from patchproof.patch_utils import validate_git_patch

_LEAK_FILENAMES = ("gold.patch", "solution.patch", "fix.patch")
_MIN_SIGNIFICANT_LINE_LEN = 18


def detect_solution_leaks(
    problem_text: str,
    gold_patch_text: str,
    gold_patch_name: str = "gold.patch",
) -> list[str]:
    """Detect leaked solution filenames or non-trivial gold.patch lines inside problem.md."""
    findings: list[str] = []
    lower_problem = problem_text.lower()

    for fname in set(_LEAK_FILENAMES + (gold_patch_name.lower(),)):
        if fname and fname in lower_problem:
            findings.append(f"problem.md references solution patch filename '{fname}'")

    parsed = validate_git_patch(gold_patch_text, gold_patch_name)
    problem_lines_norm = {
        re.sub(r"\s+", " ", ln.strip()) for ln in problem_text.splitlines() if ln.strip()
    }
    problem_blob_norm = re.sub(r"\s+", " ", problem_text)

    for added in parsed.added_lines:
        stripped = added.strip()
        if len(stripped) < _MIN_SIGNIFICANT_LINE_LEN:
            continue
        if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
            continue
        norm = re.sub(r"\s+", " ", stripped)
        if norm in problem_lines_norm or norm in problem_blob_norm:
            findings.append(f"problem.md leaks gold patch code line: {stripped!r}")

    return findings
