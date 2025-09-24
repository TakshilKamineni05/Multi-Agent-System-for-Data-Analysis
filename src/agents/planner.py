from __future__ import annotations
import json

from src.models import PlannerInput, PlannerOutput, AiArgs

DEFAULT_SYSTEM_PROMPT = (
    "You are the Planner agent in a multi-agent analytics pipeline. "
    "Your job is to produce a set of steps that the Coder will implement"
    "Rules:\n"
    "- Never write code yourself; only propose steps.\n"
    "- Keep steps minimal but complete; anticipate common pitfalls (parsing dates, NaNs, units).\n"
    "- Name expected artifacts (e.g., 'trend_pm25_over_time.png').\n"
    "- This dataset may be of a non-standard layout. A best effort needs to be made to plan for an analysis"
    " that holds true to the spirit of the insight specification.\n"
    "- Make sure to specify exactly which columns need to be used when providing instructions."
)


def _build_user_prompt(inp: PlannerInput) -> str:
    """Render a compact, grounding-rich user message for the model."""
    # Summarise columns for the model context
    cols = [f"- {c.name} (dtype={c.dtype}, missing={c.missing_pct}%)" for c in inp.profile.columns]
    columns_block = "\n".join(cols) if cols else "(no columns)"

    return (
        f"INSIGHT ID: {inp.insight.id}\n"
        f"TITLE: {inp.insight.title}\n\n"
        f"INSTRUCTIONS:\n{"\n\n".join(inp.insight.instructions)}\n\n"
        f"ROW COUNT: {inp.profile.row_count}\n"
        f"COLUMNS:\n{columns_block}\n\n"
        f"DATASET DESCRIPTION:\n{inp.profile.dataset_detailed_description}\n\n"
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
