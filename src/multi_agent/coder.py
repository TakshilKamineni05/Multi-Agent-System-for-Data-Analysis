from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple
import warnings

import pandas as pd
from langchain.chat_models import init_chat_model

from .planner import Plan, PlanItem
from .profiler import ProfileReport


@dataclass
class InsightResult:
    insight_id: str
    insight_name: str
    detected: bool
    details: Dict[str, Any]
    error: str | None = None


@dataclass
class CodeOutcome:
    results: List[InsightResult]
    errors: List[str]


class Coder:
    """
    Executes simple, deterministic analyses for each planned insight.
    This is intentionally minimal and acts as a stub – real analysis logic can be
    refined later based on user-provided instructions.
    """

    def __init__(self, dataset_path: str):
        self.dataset_path = dataset_path

    def _llm_comment(self, insight_name: str, details: Dict[str, Any]) -> str:
        """Ask an LLM for a brief comment or next-step tip for the computed details.
        Best-effort; returns empty string on failure.
        """
        try:
            llm = init_chat_model("openai:gpt-4.1-mini")
            sys = {
                "role": "system",
                "content": (
                    "You are a data analysis assistant. Provide ONE short sentence of guidance "
                    "for the given computed stats towards detecting the named insight."
                ),
            }
            usr = {
                "role": "user",
                "content": f"Insight: {insight_name}\nDetails: {details}",
            }
            msg = llm.invoke([sys, usr])
            return str(getattr(msg, "content", "")).strip()[:300]
        except Exception:
            return ""

    def run(self, profile: ProfileReport, plan: Plan, max_attempts: int = 2) -> CodeOutcome:
        df = pd.read_csv(self.dataset_path)
        results: List[InsightResult] = []
        errors: List[str] = []

        planned_items = [it for it in plan.items if it.status == "planned"]

        for it in planned_items:
            attempt = 0
            last_err: str | None = None
            while attempt < max_attempts:
                try:
                    res = self._execute_insight(df, profile, it)
                    results.append(res)
                    last_err = None
                    break
                except Exception as e:
                    last_err = str(e)
                    attempt += 1
            if last_err:
                results.append(
                    InsightResult(
                        insight_id=it.insight_id,
                        insight_name=it.insight_name,
                        detected=False,
                        details={},
                        error=last_err,
                    )
                )
                errors.append(f"{it.insight_name}: {last_err}")

        return CodeOutcome(results=results, errors=errors)

    # ---- Minimal per-insight placeholders ----
    def _execute_insight(self, df: pd.DataFrame, profile: ProfileReport, it: PlanItem) -> InsightResult:
        name = it.insight_name
        # Simple routing to stub implementations
        if name in {"Outstanding No. 1", "Outstanding Last", "Attribution", "Outstanding Top 2", "Evenness"}:
            return self._single_point_stub(df, profile, it)
        if name in {"Trend", "Seasonality", "Change Point", "Outlier"}:
            return self._time_series_stub(df, profile, it)
        if name in {"2D Clustering", "Correlation", "Cross-Measure Correlation"}:
            return self._two_measure_stub(df, profile, it)
        # Default
        return InsightResult(it.insight_id, it.insight_name, False, {"note": "No implementation"})

    def _single_point_stub(self, df: pd.DataFrame, profile: ProfileReport, it: PlanItem) -> InsightResult:
        # Pick the first numeric column and compute basic stats as placeholder
        if not profile.numeric_columns:
            raise ValueError("No numeric columns available")
        col = profile.numeric_columns[0]
        series = df[col].dropna()
        if series.empty:
            raise ValueError(f"Column {col} has no numeric data")
        details = {
            "column": col,
            "count": int(series.count()),
            "min": float(series.min()),
            "max": float(series.max()),
            "mean": float(series.mean()),
            "std": float(series.std(ddof=0)) if series.count() > 0 else 0.0,
        }
        # LLM comment
        details["llm_comment"] = self._llm_comment(it.insight_name, details)
        # Placeholder: do not claim detection yet; evaluator/spec to define thresholds later
        detected = False
        return InsightResult(it.insight_id, it.insight_name, detected, details)

    def _time_series_stub(self, df: pd.DataFrame, profile: ProfileReport, it: PlanItem) -> InsightResult:
        if not profile.datetime_columns or not profile.numeric_columns:
            raise ValueError("Time-series analysis requires datetime and numeric columns")
        tcol = profile.datetime_columns[0]
        ncol = profile.numeric_columns[0]
        # Try to parse datetime if needed
        dfx = df[[tcol, ncol]].dropna().copy()
        try:
            with warnings.catch_warnings():
                warnings.filterwarnings(
                    "ignore",
                    message="Could not infer format, so each element will be parsed individually, falling back to `dateutil`.",
                    category=UserWarning,
                )
                dfx[tcol] = pd.to_datetime(dfx[tcol])
        except Exception:
            pass
        dfx = dfx.sort_values(by=tcol)
        details = {
            "time_column": tcol,
            "value_column": ncol,
            "n_points": int(len(dfx)),
            "first_time": str(dfx[tcol].iloc[0]) if len(dfx) else None,
            "last_time": str(dfx[tcol].iloc[-1]) if len(dfx) else None,
        }
        details["llm_comment"] = self._llm_comment(it.insight_name, details)
        detected = False
        return InsightResult(it.insight_id, it.insight_name, detected, details)

    def _two_measure_stub(self, df: pd.DataFrame, profile: ProfileReport, it: PlanItem) -> InsightResult:
        if len(profile.numeric_columns) < 2:
            raise ValueError("At least two numeric columns are required")
        c1, c2 = profile.numeric_columns[:2]
        dfx = df[[c1, c2]].dropna()
        if len(dfx) > 1:
            s1 = dfx[c1]
            s2 = dfx[c2]
            # Avoid numpy warnings when either series has zero variance
            if s1.nunique() <= 1 or s2.nunique() <= 1:
                corr = 0.0
            else:
                corr_val = s1.corr(s2)
                corr = float(corr_val) if pd.notna(corr_val) else 0.0
        else:
            corr = 0.0
        details = {
            "x": c1,
            "y": c2,
            "n_points": int(len(dfx)),
            "pearson_r": corr,
        }
        details["llm_comment"] = self._llm_comment(it.insight_name, details)
        detected = False
        return InsightResult(it.insight_id, it.insight_name, detected, details)
