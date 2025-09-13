from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal, Optional

from .profiler import ProfileReport


@dataclass
class PlanItem:
    insight_id: str
    insight_name: str
    rationale: str
    status: Literal["planned", "skipped"] = "planned"


@dataclass
class Plan:
    items: List[PlanItem]
    notes: List[str]


class Planner:
    """
    Creates a lightweight plan for which insights to attempt based on the dataset profile
    and the fixed insights list provided by the user (from insights.json).
    """

    def __init__(self, insights: List[Dict]):
        self.insights = insights

    def run(self, profile: ProfileReport) -> Plan:
        items: List[PlanItem] = []
        notes: List[str] = []

        numeric_cols = profile.numeric_columns
        dt_cols = profile.datetime_columns

        # Simple capabilities heuristics
        has_time = len(dt_cols) > 0
        has_two_numeric = len(numeric_cols) >= 2
        has_numeric = len(numeric_cols) >= 1

        for ins in self.insights:
            ins_id = ins.get("id", "")
            name = ins.get("name", "")
            cat = ins.get("category", "")

            rationale = ""
            status: Literal["planned", "skipped"] = "planned"

            if name in {"Trend", "Seasonality", "Change Point", "Outlier"}:
                if not (has_time and has_numeric):
                    status = "skipped"
                    rationale = "Requires a time-like column and numeric values."
                else:
                    rationale = "Has datetime-like column(s) and numeric columns."

            elif name in {"2D Clustering", "Correlation", "Cross-Measure Correlation"}:
                if not has_two_numeric:
                    status = "skipped"
                    rationale = "Requires at least two numeric columns."
                else:
                    rationale = "At least two numeric columns available."

            else:
                # SinglePointInsight like Outstanding No. 1, Evenness, etc. need numeric
                if not has_numeric:
                    status = "skipped"
                    rationale = "Requires numeric columns."
                else:
                    rationale = "Numeric columns available."

            items.append(PlanItem(insight_id=ins_id, insight_name=name, rationale=rationale, status=status))

        if not items:
            notes.append("No insights provided.")

        return Plan(items=items, notes=notes)
