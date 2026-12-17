from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema


@dataclass(frozen=True)
class TaskManifest:
    task_id: str
    repo_path: str
    base_commit: str
    dockerfile: str
    test_command: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    tests_patch: str
    gold_patch: str
    timeout_seconds: int
    memory_limit: str = "512m"
    cpu_limit: str = "1.0"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskManifest":
        return cls(
            task_id=data["task_id"],
            repo_path=data["repo_path"],
            base_commit=data["base_commit"],
            dockerfile=data["dockerfile"],
            test_command=data["test_command"],
            fail_to_pass=list(data["fail_to_pass"]),
            pass_to_pass=list(data["pass_to_pass"]),
            tests_patch=data["tests_patch"],
            gold_patch=data["gold_patch"],
            timeout_seconds=int(data["timeout_seconds"]),
            memory_limit=str(data.get("memory_limit", "512m")),
            cpu_limit=str(data.get("cpu_limit", "1.0")),
        )


def default_schema_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / "schema" / "task.schema.json"


def load_manifest_file(bundle_dir: Path) -> tuple[dict[str, Any], Path]:
    json_path = bundle_dir / "task.json"
    if json_path.is_file():
        return json.loads(json_path.read_text(encoding="utf-8")), json_path

    for yaml_name in ("task.yaml", "task.yml"):
        yaml_path = bundle_dir / yaml_name
        if yaml_path.is_file():
            try:
                import yaml  # type: ignore[import-untyped]
            except ImportError as exc:
                raise ValueError(
                    f"Found {yaml_name} but PyYAML is not installed; install patchproof[yaml]"
                ) from exc
            loaded = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                raise ValueError(f"{yaml_name} must parse to a mapping")
            return loaded, yaml_path

    raise FileNotFoundError(
        f"No task.json (or task.yaml/task.yml) found in bundle directory: {bundle_dir}"
    )


def validate_manifest(
    bundle_dir: Path, schema_path: Path | None = None
) -> tuple[TaskManifest, list[str]]:
    errors: list[str] = []
    schema_file = schema_path or default_schema_path()
    schema = json.loads(schema_file.read_text(encoding="utf-8"))

    raw, _ = load_manifest_file(bundle_dir)
    validator = jsonschema.Draft202012Validator(schema)
    schema_errors = sorted(validator.iter_errors(raw), key=lambda e: list(e.path))
    for err in schema_errors:
        loc = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"Schema error at {loc}: {err.message}")

    if errors:
        raise ValueError("\n".join(errors))

    manifest = TaskManifest.from_dict(raw)

    # Check overlap between fail_to_pass and pass_to_pass
    overlap = set(manifest.fail_to_pass) & set(manifest.pass_to_pass)
    if overlap:
        errors.append(
            f"Tests cannot appear in both fail_to_pass and pass_to_pass: {sorted(overlap)}"
        )

    # Check required files in bundle_dir
    required_paths = [
        ("problem.md", bundle_dir / "problem.md"),
        ("repo_path", bundle_dir / manifest.repo_path),
        ("dockerfile", bundle_dir / manifest.dockerfile),
        ("tests_patch", bundle_dir / manifest.tests_patch),
        ("gold_patch", bundle_dir / manifest.gold_patch),
    ]
    for label, path in required_paths:
        if not path.exists():
            errors.append(f"Missing {label}: {path}")

    return manifest, errors
