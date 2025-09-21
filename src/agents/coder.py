# ──────────────────────────────────────────────────────────────────────────────
# File: src/agents/coder.py
# Purpose: Coder agent that translates a Planner's plan into executable Python
#          (run in E2B) and returns structured results + execution logs.
#          Uses OpenAI Responses API with tool calling and Pydantic Structured Outputs.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import json
from typing import Dict, Any, List, Optional

from openai.types.responses import ResponseFunctionToolCall
from openai import OpenAI
from pydantic import ValidationError

from src.schemas.models import (
    AiArgs,
    DatasetRef,
    InsightSpec,
    ProfilerOutput,
    PlannerOutput,
    # --- Coder schemas to be added to src/schemas/models.py ---
    # CoderInput,
    # CoderOutput,
)
from src.schemas.tools import TOOL_SCHEMAS, tool_name_to_canonical_name
from src.tools.executor import execute_tool_call

from src.schemas.models import CoderInput, CoderOutput

# Allowed tools for the Coder (keep minimal). We purposely do NOT expose any
# package installation or network tools. All analysis should rely on
# preinstalled libs (pandas, numpy, scipy, matplotlib, seaborn, scikit-learn, etc.).
_ALLOWED_TOOLS = [
    "e2b.run_python",
]

DEFAULT_SYSTEM_PROMPT = (
    "You are the Coder agent. Your job is to IMPLEMENT analysis code in small,\n"
    "incremental steps (via tool calls) that satisfy the given insight and\n"
    "acceptance criteria.\n\n"
    "Rules:\n"
    "- Use only Python in pandas/numpy/scipy/matplotlib/seaborn/scikit-learn.\n"
    "- Avoid external installs or network. Do NOT call pip, subprocess, shell,\n"
    "  or download anything.\n"
    "- Read the CSV from the path provided in the prompt.\n"
    "- Save any plots to /home/user/plots with deterministic names.\n"
    "- After each code run, inspect stdout/stderr and iterate if needed.\n"
    "- Return a CoderOutput with: success flag, result_payload (numbers/tables/paths),\n"
    "  and logs for each run (code, stdout, stderr, artifacts).\n"
)


def _build_user_prompt(inp: CoderInput) -> str:
    # Columns summary for grounding
    cols = [
        f"- {c.name} (dtype={c.dtype}, missing={c.missing_pct}%, distinct={c.distinct_count})"
        for c in (inp.profile.columns or [])
    ]
    columns_block = "\n".join(cols) if cols else "(no columns)"


    return (
            f"DATASET: {inp.dataset.csv_path}\n"
            f"INSIGHT: {inp.insight.id} — {inp.insight.title}\n\n"
            f"INSTRUCTIONS:\n{inp.insight.instructions}\n\n"
            f"ACCEPTANCE CRITERIA (JSON):\n{json.dumps(inp.insight.acceptance_criteria, indent=2)}\n\n"
            f"PROFILE (ROW COUNT): {inp.profile.row_count}\n"
            f"PROFILE (COLUMNS):\n{columns_block}\n\n"
            f"DATASET DESCRIPTION:\n{inp.profile.dataset_detailed_description}\n\n"
            f"PLANNER STEPS (natural language):\n{"\n".join(f"• {s.description} — {s.reasoning}" for s in inp.plan.plan)}"
            f"Implement and run the analysis in tool-called code blocks. Return only a CoderOutput."
    )


class Coder:
    """Coder agent using OpenAI Responses API with function tools.\n\n    Pattern mirrors the Profiler: we allow the model to request tool calls\n    (here, `e2b.run_python`) multiple times, we execute them, append outputs,\n    then ask the model to produce a final CoderOutput.\n    """

    def __init__(self, ai: AiArgs) -> None:
        self.client: OpenAI = ai.openai
        self.model: str = ai.model
        self._tool_defs = [TOOL_SCHEMAS[k] for k in _ALLOWED_TOOLS if k in TOOL_SCHEMAS]

    def run(self, inp: CoderInput, max_tool_calls: int = 12) -> CoderOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(inp)

        input_list: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        resp = self.client.responses.create(
            model=self.model,
            input=input_list,
            tools=self._tool_defs,
        )

        n_tool_calls = 0
        # Optional local shadow log (the model should also include logs in CoderOutput)
        while True:
            input_list += resp.output

            tool_uses: List[ResponseFunctionToolCall] = []
            for item in (resp.output or []):
                if item.type == "function_call":
                    tool_uses.append(item)

            # Exit condition: no more tool calls or hit the cap
            if not tool_uses or n_tool_calls >= max_tool_calls:
                try:
                    parsed = self.client.responses.parse(
                        model=self.model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": resp.output_text},
                        ],
                        text_format=CoderOutput,
                    )
                    return parsed.output_parsed
                except Exception:
                    # Fallback: JSON parse for resilience
                    try:
                        payload = json.loads(resp.output_text or "{}")
                        return CoderOutput.model_validate(payload)
                    except Exception as e:
                        raise ValidationError([f"Coder did not return valid output: {e}"]) from e

            # Execute tool calls and feed outputs back
            for call in tool_uses:
                tool_name = call.name
                args = json.loads(call.arguments or "{}")


                output = execute_tool_call(
                    tool_name_to_canonical_name(tool_name),
                    args,
                    allowed_tools=_ALLOWED_TOOLS,
                )

                n_tool_calls += 1
                input_list.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": output,
                })

            # Continue the run
            resp = self.client.responses.create(
                model=self.model,
                input=input_list,
                tools=self._tool_defs,
            )
