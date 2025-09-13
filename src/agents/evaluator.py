from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.core.io import to_abs
from src.core.logging import get_logger
from src.core.schemas import EvalReport, InsightResult, PlanItem


def check_structural(result: InsightResult, expected_metrics: List[str]) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    m = result.metrics or {}
    for k in expected_metrics:
        if k not in m:
            issues.append(f"missing_metric:{k}")
    return (len(issues) == 0), issues


def check_quality_gates(result: InsightResult, gates: Dict[str, Any]) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    m = result.metrics or {}
    # Support common gates
    if "r2_min" in gates:
        r2 = m.get("r2")
        if r2 is None or float(r2) < float(gates["r2_min"]):
            issues.append(f"r2_below_min:{r2}<{gates['r2_min']}")
    if "support_min" in gates:
        n = m.get("n")
        if n is None or int(n) < int(gates["support_min"]):
            issues.append(f"support_below_min:{n}<{gates['support_min']}")
    return (len(issues) == 0), issues


def check_artifacts(fig_paths: List[str], outputs_dir: Path) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    ok_any = False
    for p in fig_paths:
        # They might be remote in sandbox; orchestrator downloads via E2B callbacks into outputs
        # For evaluation we only check that any file exists in outputs/figs
        figs = list((outputs_dir / "figs").glob("*") )
        if figs:
            ok_any = True
            break
    if not ok_any and fig_paths:
        issues.append("missing_artifacts")
    return ok_any or not fig_paths, issues


def evaluate_insight(plan: PlanItem, result: InsightResult, run_dir: Path, code_used: str) -> EvalReport:
    logger = get_logger("evaluator")
    struct_ok, struct_issues = check_structural(result, plan.metrics_expected)
    art_ok, art_issues = check_artifacts(result.evidence.get("plots", []), run_dir)
    gates_ok, gates_issues = check_quality_gates(result, plan.quality_gates)

    issues = struct_issues + art_issues + gates_issues
    passed = struct_ok and art_ok and gates_ok

    # Heuristic for library usage
    lib_used = any(h.split(":")[0].split()[0].split(".")[0] in code_used for h in plan.library_hints)
    if not lib_used:
        issues.append("library_usage_unsure")

    score = 1.0 if passed else max(0.0, 1.0 - 0.2 * len(issues))
    fix_hint = None
    if not passed:
        fix_hint = "Check metrics keys, ensure plots call plt.show(), and meet quality gates. Prefer library functions from hints."
    return EvalReport(stage="evaluator", passed=passed, score=score, issues=issues, fix_hint=fix_hint)
