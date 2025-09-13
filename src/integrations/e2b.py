from __future__ import annotations

import json
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ..core.logging import get_logger
from ..core.io import ensure_dir


@dataclass
class RunResult:
    code: int
    stdout: str
    stderr: str
    artifacts: List[Path]


class E2BSession:
    """
    Thin wrapper around LangChain's E2BDataAnalysisTool. If unavailable, falls back to
    a constrained local exec for development. Artifacts (matplotlib figures) are saved
    into run_dir/figs via callback.
    """

    def __init__(
        self,
        run_dir: Path,
        env: Optional[Dict[str, str]] = None,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.figs_dir = ensure_dir(self.run_dir / "figs")
        self.logs_dir = ensure_dir(self.run_dir / "logs")
        self.logger = get_logger("e2b", self.logs_dir / "e2b.log")
        self.env = env or {}
        self._tool = None
        self._use_fallback = False
        self._init_tool()

    # --- Public API ---

    def upload_file(self, local_path: Path | str) -> str:
        local_path = Path(local_path)
        if self._use_fallback:
            # In fallback, the "remote" path is the same path; coder should only read.
            self.logger.info(f"[fallback] Using local path as remote: {local_path}")
            return str(local_path)
        try:
            return self._tool.upload_file(str(local_path))
        except Exception as e:
            self.logger.error(f"E2B upload failed, switching to fallback: {e}")
            self._use_fallback = True
            return str(local_path)

    def install_python_packages(self, packages: List[str] | str) -> Tuple[bool, str]:
        if isinstance(packages, str):
            packages = [packages]
        if self._use_fallback:
            # Not supported in fallback; code should avoid installing.
            msg = f"[fallback] Skipping install: {' '.join(packages)}"
            self.logger.warning(msg)
            return False, msg
        try:
            out = self._tool.install_python_packages(packages)
            return True, str(out)
        except Exception as e:
            self.logger.exception("E2B install failed")
            return False, str(e)

    def run_code(self, code: str, timeout: int = 60) -> RunResult:
        """
        Execute code in sandbox and capture stdout, stderr, and matplotlib artifacts.
        Requires that the code prints a JSON line with the final result.
        """
        if self._use_fallback:
            return self._run_locally(code)
        try:
            stdout_buf: List[str] = []
            stderr_buf: List[str] = []
            artifacts: List[Path] = []

            def on_stdout(txt: str) -> None:
                stdout_buf.append(txt)
                self.logger.info(txt.rstrip("\n"))

            def on_stderr(txt: str) -> None:
                stderr_buf.append(txt)
                self.logger.error(txt.rstrip("\n"))

            def on_artifact(path: str) -> None:
                try:
                    # path sent by LangChain/E2B; download to figs_dir
                    local_path = self._tool.download_artifact(path, str(self.figs_dir))
                    artifacts.append(Path(local_path))
                    self.logger.info(f"Artifact saved: {local_path}")
                except Exception as e:
                    self.logger.exception(f"Artifact download failed: {e}")

            # (Re)create tool each run to ensure callbacks hang off current buffers
            self._init_tool(on_stdout=on_stdout, on_stderr=on_stderr, on_artifact=on_artifact)
            out = self._tool.run(code=code, timeout=timeout)
            # LangChain tool may return an object; we rely on callbacks for streams
            return RunResult(0, "".join(stdout_buf), "".join(stderr_buf), artifacts)
        except Exception as e:
            self.logger.exception("E2B run failed, switching to fallback")
            self._use_fallback = True
            return self._run_locally(code)

    # --- Internals ---

    def _init_tool(
        self,
        on_stdout: Optional[Callable[[str], None]] = None,
        on_stderr: Optional[Callable[[str], None]] = None,
        on_artifact: Optional[Callable[[str], None]] = None,
    ) -> None:
        if self._tool is not None and self._use_fallback is False:
            # rebind callbacks if possible
            try:
                self._tool.on_stdout = on_stdout
                self._tool.on_stderr = on_stderr
                self._tool.on_artifact = on_artifact
                return
            except Exception:
                pass
        try:
            from langchain_experimental.tools import E2BDataAnalysisTool  # type: ignore
        except Exception:
            try:
                # older/newer import path attempt
                from langchain_community.tools.e2b import E2BDataAnalysisTool  # type: ignore
            except Exception:
                self.logger.warning("E2BDataAnalysisTool not available; using fallback execution.")
                self._use_fallback = True
                self._tool = None
                return
        # Prepare environment
        env_vars = {**os.environ, **self.env}
        self._tool = E2BDataAnalysisTool(
            env_vars=env_vars,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
            on_artifact=on_artifact,
        )
        self._use_fallback = False

    def _run_locally(self, code: str) -> RunResult:
        """
        Extremely limited local exec used only if E2B tool is unavailable.
        - Executes code in a clean global namespace.
        - Captures stdout/stderr via redirection.
        - Saves matplotlib figures by ensuring plt.show() is called by the code;
          for safety, we also force saving of all open figures into figs_dir.
        """
        import io
        import contextlib
        artifacts: List[Path] = []
        stdout_stream = io.StringIO()
        stderr_stream = io.StringIO()
        g: Dict[str, object] = {}
        try:
            with contextlib.redirect_stdout(stdout_stream):
                with contextlib.redirect_stderr(stderr_stream):
                    exec(code, g, g)
                    # Try to save any open figures to figs_dir as a fallback
                    try:
                        import matplotlib.pyplot as plt  # type: ignore
                        fig_path = self.figs_dir / "figure.png"
                        plt.savefig(fig_path)
                        artifacts.append(fig_path)
                    except Exception:
                        pass
            return RunResult(0, stdout_stream.getvalue(), stderr_stream.getvalue(), artifacts)
        except Exception:
            traceback.print_exc(file=stderr_stream)
            return RunResult(1, stdout_stream.getvalue(), stderr_stream.getvalue(), artifacts)
