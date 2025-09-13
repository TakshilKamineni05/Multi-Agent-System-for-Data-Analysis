from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict


def ensure_dir(path: Path | str) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def new_run_dir(base: Path | str = "outputs") -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = ensure_dir(Path(base) / f"run_{ts}")
    ensure_dir(run_dir / "figs")
    ensure_dir(run_dir / "logs")
    ensure_dir(run_dir / "sandbox")
    return run_dir


def read_json(path: Path | str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj: Any, path: Path | str) -> None:
    # Convert dataclasses to dicts recursively
    if is_dataclass(obj):
        obj = asdict(obj)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def write_text(text: str, path: Path | str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def copy_into(src: Path | str, dst_dir: Path | str) -> Path:
    dst_dir = ensure_dir(dst_dir)
    src = Path(src)
    dst = Path(dst_dir) / src.name
    shutil.copy2(src, dst)
    return dst


def to_abs(path: Path | str) -> Path:
    return Path(path).resolve()


def rel_to(base: Path | str, path: Path | str) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(base).resolve()))
    except Exception:
        return str(Path(path).resolve())


def load_catalog(path: Path | str) -> Dict[str, Any]:
    cat = read_json(path)
    if not isinstance(cat, dict) or "insights" not in cat:
        raise ValueError("Catalog must be a dict with key 'insights'.")
    return cat
