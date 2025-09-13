from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from e2b_code_interpreter import Sandbox
from src.core.logging import get_logger
from src.core.io import ensure_dir

@dataclass
class RunResult:
    code: int
    stdout: str
    stderr: str
    artifacts: List[Path]

class E2BSession:
    def __init__(self, run_dir: Path, env: Optional[Dict[str, str]] = None) -> None:
        self.run_dir = Path(run_dir)
        self.figs_dir = ensure_dir(self.run_dir / "figs")
        self.logs_dir = ensure_dir(self.run_dir / "logs")
        self.logger = get_logger("e2b", self.logs_dir / "e2b.log")
        env_vars = {**os.environ, **(env or {})}
        # v2 pattern - create(), not constructor; pass envs here if you want them available to processes
        self._tool = Sandbox.create(envs=env_vars)

    def upload_file(self, local_path: Path | str, remote_path: Optional[str] = None) -> str:
        p = Path(local_path)
        target = remote_path or f"/home/user/{p.name}"
        # v2 filesystem API
        with p.open("rb") as f:
            self._tool.files.write(target, f.read())
        return target

    def install_python_packages(self, packages: List[str] | str) -> Tuple[bool, str]:
        if isinstance(packages, str):
            packages = [packages]
        cmd = "pip install " + " ".join(packages)
        # v2 commands API
        result = self._tool.commands.run(cmd)
        ok = getattr(result, "exit_code", 0) == 0 or getattr(result, "code", 0) == 0
        out = getattr(result, "stdout", "") or ""
        err = getattr(result, "stderr", "") or ""
        return ok, (out + ("\n" + err if err else ""))

    def run_code(self, code: str, timeout: int = 60) -> RunResult:
        stdout_buf: List[str] = []
        stderr_buf: List[str] = []

        def on_stdout(msg):
            # msg may be a line or structured object depending on SDK version
            text = getattr(msg, "line", None) or str(msg)
            stdout_buf.append(text)
            self.logger.info(text.rstrip("\n"))

        def on_stderr(msg):
            text = getattr(msg, "line", None) or str(msg)
            stderr_buf.append(text)
            self.logger.error(text.rstrip("\n"))

        # v2: pass callbacks to run_code, not as attributes
        self._tool.run_code(code=code, on_stdout=on_stdout, on_stderr=on_stderr, timeout=timeout)
        return RunResult(0, "".join(stdout_buf), "".join(stderr_buf), [])

    def close(self) -> None:
        try:
            self._tool.close()
        except Exception:
            pass
