# patchproof

A reproducible coding-task bundle validator and 3-stage Dockerized patch verifier in **Python 3.12**.

`patchproof` validates task manifests against a strict JSON Schema, checks `problem.md` for accidental solution leaks, validates git unified diff patches, and executes a 3-stage offline Docker verification pipeline (`--network none` with memory, CPU, PID, and timeout limits).

---

## Architecture

```
patchproof/
├── schema/task.schema.json        # Strict Draft 2020-12 JSON Schema for task manifests
├── src/patchproof/
│   ├── cli.py                     # `patchproof validate` & `patchproof verify` CLI
│   ├── schema_validator.py        # Manifest & required-file validation
│   ├── patch_utils.py             # Git unified diff parser & syntax validator
│   ├── leak_detector.py           # Detects leaked gold.patch lines/filenames in problem.md
│   ├── docker_runner.py           # Pinned Docker build & --network none container runner
│   ├── verifier.py                # 3-stage verification + determinism check
│   └── report.py                  # pytest/JUnit output parser & JSON report writer
├── examples/
│   ├── setup_examples.py          # Reproducible generator for both demo bundles
│   ├── ttl-cache-bug/             # Demo 1: LRU+TTL boundary & capacity eviction bug
│   └── cron-window-bug/           # Demo 2: Overnight midnight rollover & boundary bug
└── tests/                         # Unit tests (mocked Docker) + @pytest.mark.docker tests
```

### 3-Stage Verification Pipeline (`patchproof verify`)
1. **Stage 1 (`base_plus_tests`)**: Checks out `base_commit`, applies `tests.patch`, and verifies that all `fail_to_pass` tests **FAIL** and all `pass_to_pass` regression tests **PASS**.
2. **Stage 2 (`gold_patch_run_1`)**: Applies `tests.patch` + `gold.patch` and verifies that **all** target and regression tests **PASS** with exit code `0`.
3. **Stage 3 (`determinism_run_2..N`)**: Repeats the gold run `--runs` times inside fresh `--network none` containers and flags any exit-code or per-test outcome mismatch.

---

## Local Setup & Commands

```bash
# 1. Install in editable mode with dev dependencies
python -m pip install -e ".[dev]"

# 2. Run linter & unit tests (no Docker daemon required)
ruff check src tests
pytest -m "not docker" -v

# 3. Validate both example task bundles
patchproof validate examples/ttl-cache-bug
patchproof validate examples/cron-window-bug

# 4. Run full 3-stage Docker verification on both example bundles (requires Docker)
patchproof verify examples/ttl-cache-bug --runs 2 --out report_ttl.json
patchproof verify examples/cron-window-bug --runs 2 --out report_cron.json

# 5. Run Docker integration tests via pytest
pytest -m docker -v
```
