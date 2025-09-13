from __future__ import annotations

from dataclasses import dataclass
from typing import List, Dict, Any
import json

from langchain.chat_models import init_chat_model

from .profiler import ProfileReport
from .planner import Plan
from .coder import CodeOutcome
from .evaluator import Feedback


@dataclass
class SummaryReport:
    highlights: List[str]
    warnings: List[str]
    next_steps: List[str]


class SummaryAgent:
    """
    Aggregates outputs of other agents (Profiler, Planner, Coder, Evaluator) and produces a concise
    summary for the end user. Uses an LLM when available, with a deterministic fallback.
    """

    def run(
        self,
        profile: ProfileReport,
        plan: Plan,
        outcome: CodeOutcome,
        fb_profile: Feedback,
        fb_plan: Feedback,
        fb_code: Feedback,
    ) -> SummaryReport:
        # Try LLM summary first
        llm_report = self._llm_summary(profile, plan, outcome, fb_profile, fb_plan, fb_code)
        if llm_report:
            return llm_report

        # Fallback: rule-based concise summary
        highlights: List[str] = []
        warnings: List[str] = []
        next_steps: List[str] = []

        # Highlights from profile
        highlights.append(f"Dataset has {profile.n_rows} rows and {profile.n_cols} columns.")
        if profile.numeric_columns:
            highlights.append(f"Numeric columns detected: {profile.numeric_columns[:5]}{' …' if len(profile.numeric_columns) > 5 else ''}")
        if profile.datetime_columns:
            highlights.append(f"Datetime-like columns: {profile.datetime_columns[:5]}{' …' if len(profile.datetime_columns) > 5 else ''}")
        for n in profile.notes[:3]:
            warnings.append(n)

        # Plan coverage
        planned = [it for it in plan.items if it.status == "planned"]
        skipped = [it for it in plan.items if it.status == "skipped"]
        highlights.append(f"Planned insights: {len(planned)}; Skipped: {len(skipped)}.")
        if skipped:
            warnings.append("Some insights were skipped due to dataset limitations.")

        # Code outcome
        detected = [r for r in outcome.results if r.detected and not r.error]
        failed = [r for r in outcome.results if r.error]
        highlights.append(f"Successful detections: {len(detected)}; Errors: {len(failed)}.")
        if outcome.errors:
            warnings.append(f"Pipeline reported errors: {outcome.errors[:3]}")

        # Evaluator feedback synthesis
        for fb in (fb_profile, fb_plan, fb_code):
            if not fb.ok:
                warnings.extend(fb.messages[:3])
        if fb_code.ok and detected:
            highlights.append("Evaluation passed for code stage.")

        # Next steps suggestions
        if skipped:
            next_steps.append("Consider adding required columns or preprocessing to enable skipped insights.")
        if failed:
            next_steps.append("Inspect errors from the coding stage and adjust logic or data cleaning accordingly.")
        if not profile.datetime_columns:
            next_steps.append("Add or parse a datetime column if time-series insights are desired.")
        if not profile.numeric_columns:
            next_steps.append("Provide numeric measures to enable most insights.")
        if not next_steps:
            next_steps.append("Review visualizations and iterate on promising insights.")

        return SummaryReport(highlights=highlights[:6], warnings=warnings[:6], next_steps=next_steps[:4])

    def _llm_summary(
        self,
        profile: ProfileReport,
        plan: Plan,
        outcome: CodeOutcome,
        fb_profile: Feedback,
        fb_plan: Feedback,
        fb_code: Feedback,
    ) -> SummaryReport | None:
        try:
            llm = init_chat_model("openai:gpt-4.1-mini")
            sys = {
                "role": "system",
                "content": (
                    "You are a senior analyst. Summarize pipeline outcomes into three lists: highlights, "
                    "warnings, next_steps. Return ONLY JSON with keys 'highlights', 'warnings', 'next_steps'. "
                    "Keep items concise and actionable."
                ),
            }
            context: Dict[str, Any] = {
                "profile": {
                    "n_rows": profile.n_rows,
                    "n_cols": profile.n_cols,
                    "numeric_columns": profile.numeric_columns,
                    "datetime_columns": profile.datetime_columns,
                    "notes": profile.notes,
                },
                "plan": {
                    "items": [
                        {"insight": it.insight_name, "status": it.status, "why": it.rationale}
                        for it in plan.items
                    ],
                    "notes": plan.notes,
                },
                "outcome": {
                    "results": [
                        {
                            "insight": r.insight_name,
                            "detected": r.detected,
                            "error": r.error,
                            "details": r.details,
                        }
                        for r in outcome.results
                    ],
                    "errors": outcome.errors,
                },
                "feedback": {
                    "profiler": {"ok": fb_profile.ok, "messages": fb_profile.messages},
                    "planner": {"ok": fb_plan.ok, "messages": fb_plan.messages},
                    "coder": {"ok": fb_code.ok, "messages": fb_code.messages},
                },
            }
            usr = {"role": "user", "content": json.dumps(context)}
            msg = llm.invoke([sys, usr])
            text = str(getattr(msg, "content", "")).strip()
            data = json.loads(text)
            highlights = [str(x) for x in data.get("highlights", [])]
            warnings = [str(x) for x in data.get("warnings", [])]
            next_steps = [str(x) for x in data.get("next_steps", [])]
            return SummaryReport(highlights=highlights, warnings=warnings, next_steps=next_steps)
        except Exception:
            return None
