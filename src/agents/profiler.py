from __future__ import annotations
from typing import Dict, Any, List
import json

from openai.types.responses import ResponseFunctionToolCall
from pydantic import ValidationError
from openai import OpenAI

from src.models import DatasetRef, ColumnSchema, ProfilerOutput, AiArgs
from src.tools.schema import TOOL_SCHEMAS, tool_name_to_canonical_name
from src.tools.executor import execute_tool_call

# List of canonical names
_ALLOWED_TOOLS = [
    "e2b.run_python",
]

DEFAULT_SYSTEM_PROMPT = (
    "You are the Profiler agent. Your sole purpose is to PROFILE the dataset.\n"
    "Strict rules:\n"
    "- Do NOT transform, rename, filter, or modify the dataset.\n"
    "- All inspection must be done by writing small, read-only pandas code via e2b.run_python\n"
    "  (e.g., infer dtypes, compute missingness %, distinct counts, and a few example values).\n"
    "- Please understand that this dataset may be multivariate or have a non-standard format. This needs to be accounted for.\n"
    "- Never write files or create plots. Do not save artifacts.\n"
    "- Return only a ProfilerOutput object."
)


def _build_user_prompt(dataset: DatasetRef) -> str:
    return (
        f"DATASET: {dataset.csv_path}\n"
        "Write pandas code in e2b.run_python that reads this CSV path directly and computes:\n"
        "- row_count\n"
        "- per-column: inferred dtype, missing_pct, distinct_count, and up to 3 example values\n"
        "- If a column is categorical (for example 'Sensor_Name') then make sure to list out all values. "
        "You might have to do more analysis and run more code to get these values.\n"
        "Return a ProfilerOutput with that information.\n"
    )


class Profiler:
    """Profiler agent using OpenAI Responses API with tool calling."""

    def __init__(self, ai: AiArgs) -> None:
        self.client: OpenAI = ai.openai
        self.model: str = ai.model
        self._tool_defs = [
            TOOL_SCHEMAS[k] for k in _ALLOWED_TOOLS if k in TOOL_SCHEMAS
        ]

    def run(self, dataset: DatasetRef, func_call_extra_args: Dict) -> ProfilerOutput:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_prompt = _build_user_prompt(dataset)

        input_list = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        # Initial call with tools enabled
        resp = self.client.responses.create(
            model=self.model,
            input=input_list,
            tools=self._tool_defs,
        )
        n_tool_calls = 0
        while True:
            input_list += resp.output

            # Collect tool uses
            tool_uses: List[ResponseFunctionToolCall] = []
            for item in (resp.output or []):
                if item.type == 'function_call':
                    tool_uses.append(item)

            if not tool_uses or n_tool_calls >= 6:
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
            for call in tool_uses:
                tool_name = call.name
                args: Dict = json.loads(call.arguments or "{}")

                output = execute_tool_call(tool_name_to_canonical_name(tool_name), args | func_call_extra_args,
                                           allowed_tools=_ALLOWED_TOOLS)
                n_tool_calls += 1
                input_list.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": output
                })

            # Continue the run
            resp = self.client.responses.create(
                model=self.model,
                input=input_list,
                tools=self._tool_defs,
            )
