from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .planner import Plan
from .profiler import ProfileReport
from .coder import CodeOutcome


@dataclass
class Feedback:
    stage: str  # "profiler" | "planner" | "coder"
    ok: bool
    messages: List[str]


class Evaluator:
    """
    Provides simple rule-based evaluation/feedback after each agent stage.
    This is a placeholder for a more sophisticated LLM-based evaluator.
    """

    def review_profile(self, profile: ProfileReport) -> Feedback:
        msgs: List[str] = []
        ok = True
        if profile.n_rows == 0:
            ok = False
            msgs.append("Dataset appears empty.")
        if not profile.numeric_columns:
            msgs.append("No numeric columns; many insights may not be actionable.")
        if not profile.datetime_columns:
            msgs.append("No datetime-like columns; time-series insights may be skipped.")
        return Feedback(stage="profiler", ok=ok, messages=msgs)

    def review_plan(self, plan: Plan) -> Feedback:
        msgs: List[str] = []
        ok = True
        planned = [it for it in plan.items if it.status == "planned"]
        if not planned:
            ok = False
            msgs.append("Plan contains no actionable insights. Provide at least one.")
        return Feedback(stage="planner", ok=ok, messages=msgs)

    def review_code(self, plan: Plan, outcome: CodeOutcome) -> Feedback:
        msgs: List[str] = []
        ok = True
        planned_names = {it.insight_name for it in plan.items if it.status == "planned"}
        produced_names = {r.insight_name for r in outcome.results}
        missing = planned_names - produced_names
        if missing:
            ok = False
            msgs.append(f"Missing results for insights: {sorted(missing)}")
        if outcome.errors:
            ok = False
            msgs.append(f"Errors encountered: {outcome.errors}")
        return Feedback(stage="coder", ok=ok, messages=msgs)
