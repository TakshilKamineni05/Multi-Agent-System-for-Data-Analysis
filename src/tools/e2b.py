from __future__ import annotations
import os
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Iterable, Any

from e2b_code_interpreter import Sandbox


# ---------- small local helpers ----------
def _ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get_logger(name: str, log_file: Path) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not any(isinstance(h, logging.FileHandler) and getattr(h, "baseFilename", "") == str(log_file)
               for h in logger.handlers):
        fh = logging.FileHandler(log_file)
        fh.setLevel(logging.INFO)
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    return logger


# ---------- preinstalled package filter ----------
_PREINSTALLED = {
    "jupyter-server", "ipykernel", "ipython", "orjson", "pandas", "matplotlib", "pillow",
    "e2b_charts", "aiohttp", "beautifulsoup4", "bokeh", "gensim", "imageio", "joblib",
    "librosa", "nltk", "numpy", "numba", "opencv-python", "openpyxl", "plotly", "kaleido",
    "pytest", "python-docx", "pytz", "requests", "scikit-image", "scikit-learn", "scipy",
    "seaborn", "soundfile", "spacy", "textblob", "tornado", "urllib3", "xarray", "xlrd", "sympy",
}


def _norm_pkg_name(s: str) -> str:
    s = s.strip()
    for sep in ("==", ">=", "<=", "~=", "!=", ">", "<"):
        if sep in s:
            s = s.split(sep, 1)[0]
            break
    if s.startswith("git+"):
        return s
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
    """v2 wrapper with correct run_code result handling."""

    def __init__(self, run_dir: Path, env: Optional[Dict[str, str]] = None):
        self.run_dir = Path(run_dir)
        self.plots_dir = _ensure_dir(self.run_dir / "figs")
        self.logs_dir = _ensure_dir(self.run_dir / "logs")
        self.logger = _get_logger("e2b", self.logs_dir / "e2b.log")
        if not os.getenv("E2B_API_KEY"):
            self.logger.error("E2B_API_KEY is not set; Sandbox.create() will fail.")
        env_vars = {**(env or {})}
        self.sandbox: Sandbox = Sandbox.create(envs=env_vars, timeout=3_600) # 1 hour
        self.artifacts = []

    # ---- files ----
    def upload_file(self, local_path: Path | str, remote_path: Optional[str] = None) -> str:
        p = Path(local_path)
        target = remote_path or f"/home/user/{p.name}"
        with p.open("rb") as f:
            self.sandbox.files.write(target, f.read())
        return target

    # ---- packages ----
    def install_python_packages(self, packages: List[str] | str) -> Tuple[bool, str, List[str]]:
        if isinstance(packages, str):
            packages = [packages]
        skipped, to_install = [], []
        for pkg in packages:
            if _norm_pkg_name(pkg) in _PREINSTALLED:
                skipped.append(pkg)
            else:
                to_install.append(pkg)
        if not to_install:
            return True, "(all packages already available; none installed)", skipped
        execn = self.sandbox.commands.run("pip install " + " ".join(to_install))
        code = getattr(execn, "exit_code", None)
        if code is None:
            code = getattr(execn, "code", 0)
        out = getattr(execn, "stdout", "") or ""
        err = getattr(execn, "stderr", "") or ""
        return code == 0, out + (("\n" + err) if err else ""), skipped

    # ---- code ----
    def run_code(self, code: str, timeout: int = 60) -> RunResult:
        stdout_buf, stderr_buf = [], []

        def on_stdout(msg):
            text = getattr(msg, "line", None) or str(msg)
            stdout_buf.append(text)
            self.logger.info(text.rstrip("\n"))

        def on_stderr(msg):
            text = getattr(msg, "line", None) or str(msg)
            stderr_buf.append(text)
            self.logger.error(text.rstrip("\n"))

        # IMPORTANT: keep the returned object; simple prints often show up here
        execn = self.sandbox.run_code(
            code, on_stdout=on_stdout, on_stderr=on_stderr, timeout=timeout
        )

        # Pull artifacts from /home/user/plots
        artifacts: List[Path] = []
        try:
            base = "/home/user/plots"
            listing = []
            try:
                listing = self.sandbox.files.list(base)
            except Exception:
                listing = []
            norm = []
            for it in listing or []:
                rp = None
                if isinstance(it, str):
                    rp = it if it.startswith("/") else f"{base}/{it}"
                elif isinstance(it, dict) and it.get("path"):
                    rp = it["path"]
                else:
                    rp = getattr(it, "path", None) or getattr(it, "name", None)
                    if rp:
                        rp = rp if str(rp).startswith("/") else f"{base}/{rp}"
                if rp:
                    norm.append(str(rp))
            for rp in norm:
                try:
                    if Path(rp).suffix.lower() not in {".png", ".jpg", ".jpeg", ".svg", ".pdf", ".json", ".md", ".pdf"}:
                        continue
                    content = self.sandbox.files.read(rp, format="bytes")
                    lp = self.plots_dir / Path(rp).name
                    with lp.open("wb") as f:
                        f.write(content if isinstance(content, (bytes, bytearray)) else bytes(str(content), "utf-8"))
                    artifacts.append(lp)
                except Exception:
                    continue
        except Exception:
            pass

        code_rc = getattr(execn, "exit_code", None)
        if code_rc is None:
            code_rc = getattr(execn, "code", 0)
        if code_rc is None:
            code_rc = 0

        self.artifacts += artifacts

        return RunResult(int(code_rc), "\n".join(stdout_buf), "\n".join(stderr_buf), artifacts)

    def close(self) -> None:
        try:
            self.sandbox.kill()
        except Exception:
            pass

    def get_artifact_paths(self) -> List[str]:
        paths = [str(x) for x in self.artifacts]
        self.logger.debug(paths)
        return paths


def run_python(e2b: E2BSession, code: str, timeout: int = 60) -> Dict[str, Any]:
    if e2b is None:
        raise RuntimeError("E2B session is not initialized/provided.")
    res = e2b.run_code(code, timeout=timeout)
    return {"stdout": res.stdout, "stderr": res.stderr, "artifacts": [str(p) for p in res.artifacts],
            "exit_code": res.code}


def upload_file(e2b: E2BSession, local_path: str | Path, remote_path: Optional[str] = None) -> str:
    if e2b is None:
        raise RuntimeError("E2B session is not initialized/provided.")
    return e2b.upload_file(local_path, remote_path)


def install_python_packages(e2b: E2BSession, packages: Iterable[str] | str) -> Dict[str, Any]:
    if e2b is None:
        raise RuntimeError("E2B session is not initialized/provided.")
    ok, output, skipped = e2b.install_python_packages(
        list(packages) if not isinstance(packages, str) else [packages])
    return {"ok": ok, "output": output, "skipped": skipped}
