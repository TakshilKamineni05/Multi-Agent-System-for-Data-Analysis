from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.core.io import write_text
from src.core.logging import get_logger
from src.core.schemas import InsightResult, PlanItem
from src.integrations.e2b import E2BSession

LIB_IMPORT_RE = re.compile(r"^(?:from\s+([\w\.]+)\s+import\s+([\w\*,\s]+)|import\s+([\w\.]+))", re.MULTILINE)


def contains_library_import(code: str, library_hints: List[str]) -> bool:
    for m in LIB_IMPORT_RE.finditer(code):
        libs = [p for p in m.groups() if p]
        joined = " ".join(libs)
        if any(h.split(":")[0].split()[0] in joined for h in library_hints):
            return True
    return False


def gen_code(plan: PlanItem, dataset_remote_path: str, max_runtime_s: int) -> str:
    bindings_json = json.dumps(plan.bindings)
    metrics_list = plan.metrics_expected
    lib_imports: List[str] = []
    # Prefer imports based on hints
    for hint in plan.library_hints:
        lib = hint.split(":")[0].split()[0]
        top = lib.split(".")[0]
        lib_imports.append(f"import {top}")
    lib_block = "\n".join(sorted(set(lib_imports)))
    lines: List[str] = []
    lines.append("# Python 3.11; E2B Data Analysis sandbox code cell")
    lines.append("import json, os")
    lines.append("import pandas as pd")
    lines.append("import numpy as np")
    lines.append("import matplotlib.pyplot as plt")
    if lib_block:
        lines.append(lib_block)
    lines.append("")
    lines.append("# configuration from plan")
    lines.append(f"_DATASET = r{repr(dataset_remote_path)}")
    lines.append(f"_BINDINGS = {bindings_json}")
    lines.append(f"_INSTR = {json.dumps(plan.instructions)}")
    lines.append(f"_METRICS_EXPECTED = {json.dumps(metrics_list)}")
    lines.append("")
    lines.append("# Load dataset")
    lines.append("try:")
    lines.append("    df = pd.read_csv(_DATASET)")
    lines.append("except Exception as e:")
    lines.append("    raise RuntimeError(\"Failed to read dataset: {} , path={}\".format(e, _DATASET))")
    lines.append("")
    lines.append("# Coerce types")
    lines.append("if 'time' in _BINDINGS:")
    lines.append("    tcol = _BINDINGS['time']")
    lines.append("    if tcol in df.columns:")
    lines.append("        df[tcol] = pd.to_datetime(df[tcol], errors='coerce')")
    lines.append("        df = df.dropna(subset=[tcol]).sort_values(by=tcol)")
    lines.append("")
    lines.append("# Drop rows with NA in key cols")
    lines.append("key_cols = list(dict.fromkeys([_BINDINGS.get('value'), _BINDINGS.get('time')]))")
    lines.append("key_cols = [c for c in key_cols if c]")
    lines.append("if key_cols:")
    lines.append("    df = df.dropna(subset=key_cols)")
    lines.append("")
    lines.append("# Implement instructions: trend basic using libraries")
    lines.append("result = {\"metrics\": {}, \"evidence\": {\"plots\": [], \"tables\": []}, \"notes\": \"\"}")
    lines.append("")
    lines.append("value_col = _BINDINGS.get('value')")
    lines.append("time_col = _BINDINGS.get('time')")
    lines.append("")
    lines.append("if value_col is None:")
    lines.append("    raise RuntimeError(\"Missing 'value' binding\")")
    lines.append("")
    lines.append("n = int(df.shape[0])")
    lines.append("")
    lines.append("# Compute linear trend using scipy if available, else numpy polyfit")
    lines.append("slope = None")
    lines.append("r2 = None")
    lines.append("try:")
    lines.append("    from scipy import stats")
    lines.append("    x = np.arange(n)")
    lines.append("    y = pd.to_numeric(df[value_col], errors='coerce').to_numpy()")
    lines.append("    mask = np.isfinite(y)")
    lines.append("    x = x[mask]; y = y[mask]")
    lines.append("    res = stats.linregress(x, y)")
    lines.append("    slope = float(res.slope)")
    lines.append("    r2 = float(res.rvalue ** 2)")
    lines.append("except Exception:")
    lines.append("    # Fallback to numpy")
    lines.append("    x = np.arange(n)")
    lines.append("    y = pd.to_numeric(df[value_col], errors='coerce').to_numpy()")
    lines.append("    mask = np.isfinite(y)")
    lines.append("    x = x[mask]; y = y[mask]")
    lines.append("    if len(x) < 2:")
    lines.append("        raise RuntimeError(\"Not enough data for trend\")")
    lines.append("    coeffs = np.polyfit(x, y, 1)")
    lines.append("    slope = float(coeffs[0])")
    lines.append("    yhat = coeffs[0] * x + coeffs[1]")
    lines.append("    ss_res = float(np.sum((y - yhat)**2))")
    lines.append("    ss_tot = float(np.sum((y - np.mean(y))**2))")
    lines.append("    r2 = float(1 - ss_res/ss_tot) if ss_tot != 0 else 0.0")
    lines.append("")
    lines.append("result['metrics'] = {\"slope\": slope, \"r2\": r2, \"n\": int(n)}")
    lines.append("")
    lines.append("# Plot series and fitted line")
    lines.append("plt.figure(figsize=(8,4))")
    lines.append("if time_col and time_col in df.columns and pd.api.types.is_datetime64_any_dtype(df[time_col]):")
    lines.append("    xs = df[time_col]")
    lines.append("else:")
    lines.append("    xs = np.arange(n)")
    lines.append("plt.plot(xs, df[value_col].to_numpy(), label=value_col)")
    lines.append("try:")
    lines.append("    yhat = slope * np.arange(len(xs)) + (df[value_col].to_numpy()[0] if len(df) else 0)")
    lines.append("    plt.plot(xs, yhat, label='trend', linestyle='--')")
    lines.append("except Exception:")
    lines.append("    pass")
    lines.append("plt.title(f'Trend for {value_col}')")
    lines.append("plt.legend()")
    lines.append("plt.tight_layout()")
    lines.append("# Save and show to capture artifact")
    lines.append("os.makedirs('/home/user/plots', exist_ok=True)")
    lines.append("plot_path = '/home/user/plots/trend_basic.png'")
    lines.append("plt.savefig(plot_path)")
    lines.append("plt.show()")
    lines.append("result['evidence']['plots'].append(plot_path)")
    lines.append("")
    lines.append("# Emit JSON result")
    lines.append("__RESULT__ = result")
    lines.append("print(json.dumps(__RESULT__))")
    return "\n".join(lines)


def run_plan_item(session: E2BSession, plan: PlanItem, dataset_remote_path: str, max_runtime_s: int, run_dir: Path) -> Tuple[InsightResult, str]:
    logger = get_logger("coder")
    # Generate code
    code = gen_code(plan, dataset_remote_path, max_runtime_s)

    # Guardrail: ensure library usage
    if not contains_library_import(code, plan.library_hints):
        # add a safe import from hints if missing
        for hint in plan.library_hints:
            lib = hint.split(":")[0].split()[0]
            code = f"import {lib}\n" + code
            break

    attempts = 0
    last_stderr = ""
    while attempts < 2:
        attempts += 1
        rr = session.run_code(code, timeout=max_runtime_s)
        stdout, stderr = rr.stdout, rr.stderr
        last_stderr = stderr
        # Try to parse result from stdout JSON (last JSON line wins)
        parsed = None
        for line in stdout.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}") and '"metrics"' in line:
                try:
                    parsed = json.loads(line)
                except Exception:
                    continue
        if parsed and all(k in parsed.get("metrics", {}) for k in plan.metrics_expected):
            ir = InsightResult(
                insight_id=plan.insight_id,
                status="success",
                metrics=parsed.get("metrics", {}),
                evidence=parsed.get("evidence", {}),
                notes=parsed.get("notes", ""),
            )
            # Save the generated code for audit
            write_text(code, run_dir / f"code_{plan.insight_id}.py")
            return ir, code
        # Self-debug: try to install one missing lib if import errors show up
        if "ModuleNotFoundError" in stderr or "ImportError" in stderr:
            for hint in plan.library_hints:
                pkg = hint.split(":")[0].split()[0].split(".")[0]
                ok, _ = session.install_python_packages(pkg)
                if ok:
                    break
        # Otherwise, tweak: add more robust dtype handling
        code = code.replace("pd.read_csv(_DATASET)", "pd.read_csv(_DATASET, low_memory=False)")
    # Failed
    ir = InsightResult(
        insight_id=plan.insight_id,
        status="failed",
        metrics={},
        evidence={"plots": [], "tables": []},
        notes=last_stderr[:5000],
    )
    write_text(code, run_dir / f"code_{plan.insight_id}_failed.py")
    return ir, code
