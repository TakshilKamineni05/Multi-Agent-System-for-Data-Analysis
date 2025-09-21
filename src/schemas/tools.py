# ──────────────────────────────────────────────────────────────────────────────
# File: src/schemas/tools.py
# Purpose: Central registry of Tool JSON Schemas (for all agents)
# Note: Planner itself does not call tools, but tools are centralised here.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any

from openai.types.responses import FunctionToolParam

# OpenAI tool/function-call schemas
# Keep these minimal and language-agnostic. They can be shared by Profiler/Coder.
TOOL_SCHEMAS: Dict[str, Any] = {
    "e2b.run_python": {
        "type": "function",
        "name": "e2b-run_python",
        "description": "Execute a Python string inside an isolated E2B sandbox and return stdout, stderr, and saved artifact paths.",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "The complete Python source to execute. Prefer libraries over handwritten math.",
                }
            },
            "required": ["code"],
            "additionalProperties": False,
        },

    },
    "viz.save_plot": {
        "type": "function",
        "name": "viz-save_plot",
        "description": "Persist the current matplotlib figure to /artifacts/<fig_name>.png",
        "parameters": {
            "type": "object",
            "properties": {"fig_name": {"type": "string"}},
            "required": ["fig_name"],
            "additionalProperties": False,
        },
    },
}


def tool_name_to_canonical_name(name: str) -> str:
    prefix, _, func = name.partition("-")
    return f"{prefix}.{func}"

def canonincal_name_to_path(name: str) -> str:
    prefix, _, func = name.partition(".")
    return f"src.tools.{prefix}.{func}"
