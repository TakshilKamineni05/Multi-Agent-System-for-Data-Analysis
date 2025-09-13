from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import json

from langchain.chat_models import init_chat_model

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
    Provides LLM-powered evaluation/feedback after each agent stage with a rule-based fallback.
    """

    def _llm_feedback(self, stage: str, context: Dict[str, Any]) -> Feedback | None:
        """Ask an LLM to produce JSON feedback: {"ok": bool, "messages": [str, ...]}.
        Returns None on failure to parse or API issues.
        """
        try:
            llm = init_chat_model("openai:gpt-4.1-mini")
            sys = {
                "role": "system",
                "content": (
                    "You are a strict evaluator for a multi-agent data analysis pipeline. "
                    "Return ONLY a compact JSON object with keys ok (boolean) and messages (array of strings). "
                    "No extra text."
                ),
            }
            usr = {"role": "user", "content": json.dumps({"stage": stage, "context": context})}
            msg = llm.invoke([sys, usr])
            text = str(getattr(msg, "content", "")).strip()
            data = json.loads(text)
            ok = bool(data.get("ok", False))
            messages = [str(m) for m in data.get("messages", [])]
            return Feedback(stage=stage, ok=ok, messages=messages)
        except Exception:
            return None

    def review_profile(self, profile: ProfileReport) -> Feedback:
        # First try LLM
        fb = self._llm_feedback(
            "profiler",
            {
                "n_rows": profile.n_rows,
                "n_cols": profile.n_cols,
                "numeric_columns": profile.numeric_columns,
                "datetime_columns": profile.datetime_columns,
                "notes": profile.notes,
            },
        )
        if fb:
            return fb
        # Fallback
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
        # First try LLM
        fb = self._llm_feedback(
            "planner",
            {"items": [{"insight": it.insight_name, "status": it.status, "why": it.rationale} for it in plan.items],
             "notes": plan.notes},
        )
        if fb:
            return fb
        # Fallback
        msgs: List[str] = []
        ok = True
        planned = [it for it in plan.items if it.status == "planned"]
        if not planned:
            ok = False
            msgs.append("Plan contains no actionable insights. Provide at least one.")
        return Feedback(stage="planner", ok=ok, messages=msgs)

    def review_code(self, plan: Plan, outcome: CodeOutcome) -> Feedback:
        # First try LLM
        fb = self._llm_feedback(
            "coder",
            {
                "planned": [it.insight_name for it in plan.items if it.status == "planned"],
                "results": [
                    {"insight": r.insight_name, "detected": r.detected, "error": r.error, "details": r.details}
                    for r in outcome.results
                ],
                "errors": outcome.errors,
            },
        )
        if fb:
            return fb
        # Fallback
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
