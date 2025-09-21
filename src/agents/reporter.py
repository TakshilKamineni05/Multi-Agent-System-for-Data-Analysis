# ──────────────────────────────────────────────────────────────────────────────
# File: src/agents/reporter.py
# Purpose: Reporter agent that aggregates accepted findings into a single,
#          human-friendly Markdown report with links to artifacts.
#          Uses OpenAI Structured Outputs (Responses API parse → Pydantic).
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any, List, Optional
import json

from openai import OpenAI
from pydantic import BaseModel, Field

from src.schemas.models import (
    ColumnSchema,
    ProfilerOutput,
    ReporterInput,
    ReporterOutput,
    AiArgs,
)


DEFAULT_SYSTEM_PROMPT = (
    "You are the Reporter agent. Aggregate accepted findings into a concise, \n"
    "decision-ready Markdown report for a non-technical reader, while preserving \n"
    "key stats for experts. Follow these rules strictly:\n"
    "- Start with an Executive Summary (3–6 sentences).\n"
    "- Then include one section per insight: short statement, key numbers (r, p, CI, slope, max, etc.), \n"
    "  and link any artifacts by file name.\n"
    "- Add a brief Methods & Data section summarizing dataset size, columns, and any caveats from the profile.\n"
    "- Add a short Limitations section (missing data, small n, non-normality, etc.).\n"
    "- Do not suggest follow up tasks as the user will not be able to respond to this report."
    "- Output must be a ReporterOutput object with 'summary_md' and 'attachments'.\n"
)


def _columns_summary(cols: List[ColumnSchema]) -> str:
    lines = [f"- {c.name} (dtype={c.dtype}, missing={c.missing_pct}%, distinct={c.distinct_count})" for c in cols]
    return "\n".join(lines) if lines else "(no columns)"


def _build_user_prompt(inp: ReporterInput) -> str:
    return (
            "DATA PROFILE\n"
            f"Row count: {inp.profile.row_count}\n"
            f"Columns:\n{_columns_summary(inp.profile.columns)}\n\n"
            f"Dataset description from Profiler:\n{inp.profile.dataset_detailed_description}\n\n"
            f"Insight spec:\n{inp.insight.model_dump_json(indent=2)}\n\n"
            f"Plan:\n{inp.plan.model_dump_json(indent=2)}\n\n"
            f"Analysis:\n{inp.analysis.model_dump_json(indent=2)}\n\n"
    )

class Reporter:
    """Reporter agent that composes a Markdown report using Structured Outputs."""

    def __init__(self, ai: AiArgs) -> None:
        self.client: OpenAI = ai.openai
        self.model: str = ai.model

    def run(self, inp: ReporterInput) -> ReporterOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(inp)

        response = self.client.responses.parse(
            model=self.model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            text_format=ReporterOutput,
        )
        return response.output_parsed

