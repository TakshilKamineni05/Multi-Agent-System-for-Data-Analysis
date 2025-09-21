# ──────────────────────────────────────────────────────────────────────────────
# File: src/agents/profiler.py
# Purpose: Profiler agent that inspects a CSV dataset and returns a structured
#          schema/profile. Tool-enabled via E2B only; read-only profiling.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any, List
import json

from openai.types.responses import ResponseFunctionToolCall
from pydantic import ValidationError
from openai import OpenAI

from src.schemas.models import DatasetRef, ColumnSchema, ProfilerOutput, AiArgs
from src.schemas.tools import TOOL_SCHEMAS
from src.tools.executor import execute_tool_call

_ALLOWED_TOOLS = [
    "e2b.run_python",   # read-only profiling code only
]

DEFAULT_SYSTEM_PROMPT = (
    "You are the Profiler agent. Your sole purpose is to PROFILE the dataset.\n"
    "Strict rules:\n"
    "- Do NOT transform, rename, filter, or modify the dataset.\n"
    "- All inspection must be done by writing small, read-only pandas code via e2b.run_python\n"
    "  (e.g., infer dtypes, compute missingness %, distinct counts, and a few example values).\n"
    "- Never write files or create plots. Do not save artifacts.\n"
    "- Return only a ProfilerOutput object."
)

def _build_user_prompt(dataset: DatasetRef) -> str:
    return (
        f"DATASET: {dataset.csv_path}\n"
        "Write pandas code in e2b.run_python that reads this CSV path directly and computes:\n"
        "- row_count\n"
        "- per-column: inferred dtype, missing_pct, distinct_count, and up to 3 example values\n"
        "Return a ProfilerOutput with that information."
    )

class Profiler:
    """Profiler agent using OpenAI Responses API with tool calling."""

    def __init__(self, ai: AiArgs) -> None:
        self.client: OpenAI = ai.openai
        self.model: str = ai.model
        self._tool_defs = [
            TOOL_SCHEMAS[k] for k in _ALLOWED_TOOLS if k in TOOL_SCHEMAS
        ]

    def run(self, dataset: DatasetRef) -> ProfilerOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(dataset)

        input_list=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        # Initial call with tools enabled
        resp = self.client.responses.create(
            model=self.model,
            input=input_list,
            tools=self._tool_defs,
        )

        while True:
            input_list += resp.output

            # Collect tool uses
            tool_uses: List[ResponseFunctionToolCall] = []
            for item in (resp.output or []):
                if item.type == 'function_call':
                    tool_uses.append(item)

            if not tool_uses:
                # Try to parse final ProfilerOutput
                try:
                    parsed = self.client.responses.parse(
                        model=self.model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": resp.output_text},
                        ],
                        text_format=ProfilerOutput,
                    )
                    return parsed.output_parsed
                except Exception:
                    # Fallback: JSON parse
                    try:
                        payload = json.loads(resp.output_text or "{}")
                        return ProfilerOutput.model_validate(payload)
                    except Exception as e:
                        raise ValidationError([f"Profiler did not return valid output: {e}"]) from e

            # Execute tools centrally with allowed list
            tool_outputs = []
            for call in tool_uses:
                tool_name = call.name
                call_id = call.id
                args = json.loads(call.args or "{}")

                # Extra safeguard for Profiler e2b code
                # if tool_name == "e2b.run_python":
                #     code = args.get("code", "")
                #     forbidden = ["to_csv(", "open(", "plt.savefig(", "os.remove(", "subprocess", "shutil", "Path.write_text", "Path.write_bytes"]
                #     if any(f in code for f in forbidden):
                #         output = json.dumps({"error": "Write/exec operations are not allowed in Profiler."})
                #     else:
                #         output = execute_tool_call(tool_name, args, allowed_tools=_ALLOWED_TOOLS)
                # else:
                output = execute_tool_call(tool_name, args, allowed_tools=_ALLOWED_TOOLS)

                input_list.append({
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": output
                })

            # Continue the run
            resp = self.client.responses.create(
                model=self.model,
                input=input_list,
                tools=self._tool_defs,
            )
