from __future__ import annotations

import re
from dataclasses import dataclass

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class PatchValidationResult:
    valid: bool
    files_touched: list[str]
    added_lines: list[str]
    errors: list[str]


def validate_git_patch(patch_text: str, patch_name: str = "patch") -> PatchValidationResult:
    """Validate unified git diff structure and extract touched files & added lines."""
    errors: list[str] = []
    files_touched: list[str] = []
    added_lines: list[str] = []

    if not patch_text.strip():
        return PatchValidationResult(
            valid=False,
            files_touched=[],
            added_lines=[],
            errors=[f"{patch_name} is empty"],
        )

    lines = patch_text.splitlines()
    saw_diff_header = False
    saw_hunk = False
    in_hunk = False

    for idx, line in enumerate(lines, start=1):
        m_diff = _DIFF_HEADER_RE.match(line)
        if m_diff:
            saw_diff_header = True
            in_hunk = False
            b_path = m_diff.group(2)
            if b_path not in files_touched:
                files_touched.append(b_path)
            continue

        if line.startswith("--- ") or line.startswith("+++ ") or line.startswith("index "):
            in_hunk = False
            continue
        if line.startswith("new file mode ") or line.startswith("deleted file mode "):
            in_hunk = False
            continue

        if _HUNK_HEADER_RE.match(line):
            if not saw_diff_header:
                errors.append(f"{patch_name}:{idx}: hunk header before 'diff --git'")
            saw_hunk = True
            in_hunk = True
            continue

        if in_hunk:
            if line.startswith("+") and not line.startswith("+++"):
                added_lines.append(line[1:])
            elif line.startswith("-") and not line.startswith("---"):
                pass
            elif line.startswith(" ") or line == "" or line.startswith("\\ No newline"):
                pass
            else:
                errors.append(f"{patch_name}:{idx}: unexpected line inside hunk: {line!r}")

    if not saw_diff_header:
        errors.append(f"{patch_name}: missing 'diff --git a/... b/...' header")
    if not saw_hunk:
        errors.append(f"{patch_name}: missing '@@ -... +... @@' hunk header")

    return PatchValidationResult(
        valid=len(errors) == 0,
        files_touched=files_touched,
        added_lines=added_lines,
        errors=errors,
    )
