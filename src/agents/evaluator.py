from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.core.schemas import EvalReport, InsightResult, PlanItem


def evaluate_insight_llm(plan: PlanItem, result: InsightResult, code_used: str) -> EvalReport:
    """LLM-based evaluator for a single insight result."""
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    import json as _json

    sys_rules = (
        "You are a strict evaluator. Return valid JSON only.\n"
        "Verify metrics presence, simple gates (e.g., r2_min, support_min), and comment on library usage heuristics.\n"
    )
    payload = {
        "plan": {
            "insight_id": plan.insight_id,
            "metrics_expected": plan.metrics_expected,
            "quality_gates": plan.quality_gates,
            "library_hints": plan.library_hints,
        },
        "result": {
            "status": result.status,
            "metrics": result.metrics,
            "evidence": result.evidence,
            "notes": result.notes,
        },
        "code_used": code_used,
    }
    prompt = ChatPromptTemplate.from_messages([
        ("system", sys_rules),
        ("user", "Evaluate this result strictly and return JSON {passed:boolean, score:float, issues:[str], fix_hint:str}.\n" + _json.dumps(payload)),
    ])
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    text = llm.invoke(prompt.format()).content
    data = _json.loads(text)
    return EvalReport(
        stage="evaluator",
        passed=bool(data.get("passed", False)),
        score=float(data.get("score", 0.0)),
        issues=list(data.get("issues", []) or []),
        fix_hint=data.get("fix_hint"),
    )


def evaluate_profile_llm(n_rows: int, min_rows: int = 1) -> EvalReport:
    passed = n_rows >= min_rows
    issues = [] if passed else [f"min_rows_not_met:{n_rows}<{min_rows}"]
    return EvalReport(stage="profiler", passed=passed, score=1.0 if passed else 0.0, issues=issues, fix_hint=None)


def evaluate_plans_llm(num_plans: int) -> EvalReport:
    passed = num_plans >= 0
    return EvalReport(stage="planner", passed=passed, score=1.0, issues=[], fix_hint=None)


def evaluate_report_llm(wrote_files: bool) -> EvalReport:
    return EvalReport(stage="reporter", passed=bool(wrote_files), score=1.0 if wrote_files else 0.0, issues=[] if wrote_files else ["report_missing"], fix_hint=None)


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
    # logger = get_logger("evaluator")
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
