# ──────────────────────────────────────────────────────────────────────────────
# File: src/tools/e2b.py
# Purpose: E2B-backed functions. Concrete integration based on provided pattern.
#          Exposes module-level helpers and the tool-facing `run_python`.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import os
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Iterable, Any

from e2b_code_interpreter import Sandbox


# ── Minimal local helpers (avoid cross-module deps) ──────────────────────────

def _ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get_logger(name: str, log_file: Path) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not any(isinstance(h, logging.FileHandler) and h.baseFilename == str(log_file) for h in logger.handlers):
        fh = logging.FileHandler(log_file)
        fh.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    return logger


# ── Preinstalled / blocked packages (skip pip install) ───────────────────────
# Provided by user. We normalize names to bare package (left of '==', '>=', etc.)
_PREINSTALLED = {
    "jupyter-server", "ipykernel", "ipython", "orjson", "pandas", "matplotlib", "pillow",
    "e2b_charts", "aiohttp", "beautifulsoup4", "bokeh", "gensim", "imageio", "joblib",
    "librosa", "nltk", "numpy", "numba", "opencv-python", "openpyxl", "plotly", "kaleido",
    "pytest", "python-docx", "pytz", "requests", "scikit-image", "scikit-learn", "scipy",
    "seaborn", "soundfile", "spacy", "textblob", "tornado", "urllib3", "xarray", "xlrd", "sympy",
}


def _norm_pkg_name(s: str) -> str:
    s = s.strip()
    for sep in ["==", ">=", "<=", "~=", "!=", ">", "<"]:
        if sep in s:
            s = s.split(sep, 1)[0]
            break
    if s.startswith("git+"):
        return s  # allow VCS installs explicitly
    # normalize extras like package[extra]
    if "[" in s:
        s = s.split("[", 1)[0]
    return s.lower().replace("_", "-")


@dataclass
class RunResult:
    code: int
    stdout: str
    stderr: str
    artifacts: List[Path]


class E2BSession:
    """Thin wrapper around E2B Sandbox (v2 style) with logging and artifact sync."""

    def __init__(self, run_dir: Path, env: Optional[Dict[str, str]] = None) -> None:
        self.run_dir = Path(run_dir)
        self.plots_dir = _ensure_dir(self.run_dir / "figs")
        self.logs_dir = _ensure_dir(self.run_dir / "logs")
        self.logger = _get_logger("e2b", self.logs_dir / "e2b.log")
        env_vars = {**os.environ, **(env or {})}
        self._tool = Sandbox.create(envs=env_vars)

    # ── Files ────────────────────────────────────────────────────────────────
    def upload_file(self, local_path: Path | str, remote_path: Optional[str] = None) -> str:
        p = Path(local_path)
        target = remote_path or f"/home/user/{p.name}"
        with p.open("rb") as f:
            self._tool.files.write(target, f.read())
        return target

    # ── Packages ─────────────────────────────────────────────────────────────
    def install_python_packages(self, packages: List[str] | str) -> Tuple[bool, str, List[str]]:
        """Install packages with pip *excluding* preinstalled ones.
        Returns (ok, combined_output, skipped_packages)
        """
        if isinstance(packages, str):
            packages = [packages]
        skipped: List[str] = []
        to_install: List[str] = []
        for pkg in packages:
            name = _norm_pkg_name(pkg)
            if name in _PREINSTALLED:
                skipped.append(pkg)
            else:
                to_install.append(pkg)
        if not to_install:
            return True, "(all packages already available; none installed)", skipped
        cmd = "pip install " + " ".join(to_install)
        result = self._tool.commands.run(cmd)
        ok = getattr(result, "exit_code", 0) == 0 or getattr(result, "code", 0) == 0
        out = getattr(result, "stdout", "") or ""
        err = getattr(result, "stderr", "") or ""
        return ok, (out + ("\n" + err if err else "")), skipped

    # ── Code ─────────────────────────────────────────────────────────────────
    def run_code(self, code: str, timeout: int = 60) -> RunResult:
        stdout_buf: List[str] = []
        stderr_buf: List[str] = []

        def on_stdout(msg):
            text = getattr(msg, "line", None) or str(msg)
            stdout_buf.append(text)
            self.logger.info(text.rstrip("\n"))

        def on_stderr(msg):
            text = getattr(msg, "line", None) or str(msg)
            stderr_buf.append(text)
            self.logger.error(text.rstrip("\n"))

        self._tool.run_code(code=code, on_stdout=on_stdout, on_stderr=on_stderr, timeout=timeout)

        # Collect artifacts saved by code under /home/user/plots
        artifacts: List[Path] = []
        try:
            remote_plots = "/home/user/plots"
            listing = []
            try:
                listing = self._tool.files.list(remote_plots)
            except Exception:
                listing = []
            norm_paths: List[str] = []
            for it in listing or []:
                rp = None
                if isinstance(it, str):
                    rp = it if it.startswith("/") else f"{remote_plots}/{it}"
                elif isinstance(it, dict) and it.get("path"):
                    rp = it["path"]
                else:
                    rp = getattr(it, "path", None) or getattr(it, "name", None)
                    if rp:
                        rp = rp if str(rp).startswith("/") else f"{remote_plots}/{rp}"
                if rp:
                    norm_paths.append(str(rp))

            exts = {".png", ".jpg", ".jpeg", ".svg", ".pdf"}
            for rp in norm_paths:
                try:
                    if Path(rp).suffix.lower() not in exts:
                        continue
                    content = self._tool.files.read(rp)
                    lp = self.plots_dir / Path(rp).name
                    with lp.open("wb") as f:
                        f.write(content if isinstance(content, (bytes, bytearray)) else bytes(str(content), "utf-8"))
                    artifacts.append(lp)
                except Exception:
                    continue
        except Exception:
            pass

        return RunResult(0, "".join(stdout_buf), "".join(stderr_buf), artifacts)

    def close(self) -> None:
        try:
            self._tool.close()
        except Exception:
            pass


# ── Module-level session management + tool-facing API ─────────────────────────
_session: Optional[E2BSession] = None


def init(run_dir: str | Path, env: Optional[Dict[str, str]] = None) -> None:
    global _session
    _session = E2BSession(Path(run_dir), env=env)


def run_python(code: str, timeout: int = 60) -> Dict[str, Any]:
    """Tool entrypoint that executes Python code in the current E2B session.
    Returns a dict with stdout, stderr, and artifacts (local paths as strings).
    """
    if _session is None:
        raise RuntimeError("E2B session is not initialized. Call tools.e2b.init(run_dir, env) first.")
    res = _session.run_code(code, timeout=timeout)
    return {
        "stdout": res.stdout,
        "stderr": res.stderr,
        "artifacts": [str(p) for p in res.artifacts],
    }


def upload_file(local_path: str | Path, remote_path: Optional[str] = None) -> str:
    if _session is None:
        raise RuntimeError("E2B session is not initialized. Call tools.e2b.init(run_dir, env) first.")
    return _session.upload_file(local_path, remote_path)


def install_python_packages(packages: Iterable[str] | str) -> Dict[str, Any]:
    if _session is None:
        raise RuntimeError("E2B session is not initialized. Call tools.e2b.init(run_dir, env) first.")
    ok, output, skipped = _session.install_python_packages(
        list(packages) if not isinstance(packages, str) else [packages])
    return {"ok": ok, "output": output, "skipped": skipped}


def close() -> None:
    global _session
    if _session is not None:
        _session.close()
        _session = None
