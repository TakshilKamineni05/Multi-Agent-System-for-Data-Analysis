from __future__ import annotations

import json
from typing import Dict, Any, List

from openai import OpenAI
from openai.types.responses import ResponseFunctionToolCall
from pydantic import ValidationError

from src.models import (
    AiArgs,
    InsightSpec,
    ReporterOutput,
)
from src.tools.schema import TOOL_SCHEMAS, tool_name_to_canonical_name
from src.tools.executor import execute_tool_call
from src.tools.e2b import E2BSession

_ALLOWED_TOOLS = [
    "e2b.run_python",
]

DEFAULT_SYSTEM_PROMPT = (
    # One agent to do it all:
    "You are the (single) Coder agent. You must do EVERYTHING end-to-end:\n"
    "1) PROFILE the dataset from the given CSV path using pandas (read-only).\n"
    "2) PLAN minimal steps to satisfy each requested insight (anticipate dates/NaNs/units pitfalls).\n"
    "3) IMPLEMENT small, incremental Python code blocks via the e2b.run_python tool only.\n"
    "   - No network, no pip, no shell. Use pandas/numpy/scipy/matplotlib/seaborn/sklearn only.\n"
    "   - Read the CSV exactly from the provided path.\n"
    "   - Save any plots to /home/user/plots with deterministic names.\n"
    "   - After each run, inspect output and iterate until acceptance criteria are met.\n"
    "4) REPORT: Produce a decision-ready Markdown report with:\n"
    "   - Executive Summary (3–6 sentences)\n"
    "   - One section per insight: clear statement + key numbers (r, p, CI, slope, max, etc.) "
    "     and list any generated artifact file names\n"
    "   - Methods & Data (row count, columns, caveats)\n"
    "   - Limitations (missing data, small n, non-normality, etc.)\n"
    "Return ONLY a ReporterOutput object with fields:\n"
    "  - summary_md: the full markdown report\n"
    "  - attachments: list of artifact file paths you created (plots, tables, etc.)\n"
)

def _build_user_prompt(
        csv_remote_path: str,
        insights: List[InsightSpec],
        dataset_description: str | None = None,
) -> str:
    insights_block = "\n\n".join(
        [
            (
                    f"INSIGHT {i+1}:\n"
                    f"- id: {ins.id}\n"
                    f"- title: {ins.title}\n"
                    f"- instructions:\n" + "\n".join([f"  • {s}" for s in (ins.instructions or [])])
            )
            for i, ins in enumerate(insights)
        ]
    ) if insights else "(no insights provided)"

    return (
        f"DATASET CSV PATH (remote for e2b): {csv_remote_path}\n\n"
        "TASK:\n"
        "- Profile, plan, implement (via tool calls), and then compile a final Markdown report.\n"
        "- Save plots to /home/user/plots with stable, insight-specific filenames.\n"
        "- Use only e2b.run_python for execution; do not attempt installation or networking.\n\n"
        f"DATASET DESCRIPTION (optional):\n{dataset_description or '(none)'}\n\n"
        f"REQUESTED INSIGHTS:\n{insights_block}\n\n"
        "Return ONLY a ReporterOutput JSON object."
    )


class SingleAgent:
    """Single agent that profiles, plans, executes, and reports."""

    def __init__(self, ai: AiArgs):
        self.client: OpenAI = ai.openai
        self.model: str = ai.model
        self._tool_defs = [TOOL_SCHEMAS[k] for k in _ALLOWED_TOOLS if k in TOOL_SCHEMAS]

    def run(
            self,
            *,
            e2b: E2BSession,
            csv_remote_path: str,
            insights: List[InsightSpec],
            dataset_description: str | None = None,
            max_tool_calls: int = 24,
    ) -> ReporterOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(csv_remote_path, insights, dataset_description)

        input_list: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        # Initial model call
        resp = self.client.responses.create(
            model=self.model,
            input=input_list,
            tools=self._tool_defs,
        )

        n_tool_calls = 0
        while True:
            # Append assistant output into the conversation
            input_list += (resp.output or [])

            # Collect any tool calls
            tool_uses: List[ResponseFunctionToolCall] = []
            for item in (resp.output or []):
                if item.type == "function_call":
                    tool_uses.append(item)

            # Stop condition: no tools OR hit cap -> parse final ReporterOutput
            if not tool_uses or n_tool_calls >= max_tool_calls:
                try:
                    parsed = self.client.responses.parse(
                        model=self.model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": resp.output_text},
                        ],
                        text_format=ReporterOutput,
                        strict=False,
                    )
                    out = parsed.output_parsed
                    # Merge any files the model listed with the real artifacts captured by e2b
                    attachments = sorted({*(out.attachments or []), *e2b.artifacts})
                    return ReporterOutput(summary_md=out.summary_md, attachments=attachments)
                except Exception:
                    # Fallback robust JSON parse
                    try:
                        payload = json.loads(resp.output_text or "{}")
                        # Merge attachments with e2b artifacts if present
                        attachments = sorted({*payload.get("attachments", []), *e2b.artifacts})
                        payload["attachments"] = attachments
                        return ReporterOutput.model_validate(payload)
                    except Exception as e:
                        raise ValidationError([f"SingleAgent did not return valid ReporterOutput: {e}"]) from e

            # Execute tool calls
            for call in tool_uses:
                tool_name = call.name
                args = json.loads(call.arguments or "{}")

                output = execute_tool_call(
                    tool_name_to_canonical_name(tool_name),
                    {**args, "e2b": e2b},  # pass session through
                    allowed_tools=_ALLOWED_TOOLS,
                )
                n_tool_calls += 1

                # Feed the tool output back
                input_list.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": output,
                })

            # Continue loop
            resp = self.client.responses.create(
                model=self.model,
                input=input_list,
                tools=self._tool_defs,
            )