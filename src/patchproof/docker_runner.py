from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False


class DockerRunner:
    """Thin wrapper around Docker CLI for isolated, offline task verification."""

    def build_image(self, context_dir: Path, dockerfile: Path, tag: str) -> CommandResult:
        cmd = [
            "docker",
            "build",
            "-f",
            str(dockerfile),
            "-t",
            tag,
            str(context_dir),
        ]
        return self._run(cmd, timeout=600)

    def run_container(
        self,
        image_tag: str,
        shell_command: str,
        *,
        timeout_seconds: int,
        memory_limit: str = "512m",
        cpu_limit: str = "1.0",
        mounts: list[tuple[Path, str, bool]] | None = None,
    ) -> CommandResult:
        cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--memory",
            memory_limit,
            "--cpus",
            cpu_limit,
            "--pids-limit",
            "128",
        ]
        for host_path, container_path, read_only in mounts or []:
            mode = "ro" if read_only else "rw"
            cmd.extend(["-v", f"{host_path.resolve()}:{container_path}:{mode}"])

        cmd.extend([image_tag, "sh", "-lc", shell_command])
        return self._run(cmd, timeout=timeout_seconds)

    def _run(self, cmd: list[str], timeout: int) -> CommandResult:
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            elapsed = time.monotonic() - start
            return CommandResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_seconds=round(elapsed, 3),
                timed_out=False,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed = time.monotonic() - start
            stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return CommandResult(
                exit_code=124,
                stdout=stdout,
                stderr=stderr,
                duration_seconds=round(elapsed, 3),
                timed_out=True,
            )
