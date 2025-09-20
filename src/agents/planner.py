# ──────────────────────────────────────────────────────────────────────────────
# File: src/agents/planner.py
# Purpose: Concrete Planner agent that produces a stepwise plan using
#          OpenAI Structured Outputs that conform to the PlannerOutput Pydantic model.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import json
from typing import Optional
from pydantic import ValidationError

from openai import OpenAI

from src.schemas.models import PlannerInput, PlannerOutput, PlanStep, AiArgs

DEFAULT_SYSTEM_PROMPT = (
    "You are the Planner agent in a multi-agent analytics pipeline. "
    "Your job is to produce a minimal, deterministic plan of Python steps that the Coder "
    "will implement"
    "Rules:\n"
    "- Never execute code yourself; only propose steps.\n"
    "- Keep steps minimal but complete; anticipate common pitfalls (parsing dates, NaNs, units).\n"
    "- Name expected artifacts deterministically (e.g., 'trend_pm25_over_time.png').\n"
    "- Ensure that referenced columns exist given the profile.\n"
)


def _build_user_prompt(inp: PlannerInput) -> str:
    """Render a compact, grounding-rich user message for the model."""
    # Summarize columns for the model context
    cols = [f"- {c.name} (dtype={c.dtype}, missing={c.missing_pct}%)" for c in inp.profile.columns]
    columns_block = "\n".join(cols) if cols else "(no columns)"

    preview = inp.dataset.sample_preview or "(no preview provided)"

    return (
        f"INSIGHT ID: {inp.insight.id}\n"
        f"TITLE: {inp.insight.title}\n\n"
        f"INSTRUCTIONS:\n{inp.insight.instructions}\n\n"
        f"ACCEPTANCE CRITERIA (JSON):\n{json.dumps(inp.insight.acceptance_criteria, indent=2)}\n\n"
        f"DATASET: {inp.dataset.csv_path}\n"
        f"ROW COUNT: {inp.profile.row_count}\n"
        f"COLUMNS:\n{columns_block}\n\n"
        f"PREVIEW:\n{preview}\n\n"
        "Return only a structured plan conforming to the PlannerOutput schema."
    )


class Planner:
    """Planner agent that calls OpenAI with Structured Outputs (strict schema)."""

    def __init__(
            self,
            ai: AiArgs,
    ) -> None:
        self.client = ai.openai
        self.model = ai.model


    def run(self, inp: PlannerInput) -> PlannerOutput | None:
        """Invoke the LLM and return a validated PlannerOutput.

        Raises:
            ValidationError: if the model's response does not conform after validation.
            openai.APIError: any API-level failures are propagated.
        """
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(inp)

        response = self.client.responses.parse(
            model=self.model,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            text_format=PlannerOutput,
        )

        return response.output_parsed
