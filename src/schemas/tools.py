# ──────────────────────────────────────────────────────────────────────────────
# File: src/schemas/tools.py
# Purpose: Central registry of Tool JSON Schemas (for all agents)
# Note: Planner itself does not call tools, but tools are centralised here.
# ──────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import Dict, Any


# OpenAI tool/function-call schemas (JSON Schema draft-07 style)
# Keep these minimal and language-agnostic. They can be shared by Profiler/Coder.
TOOL_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "e2b.run_python": {
        "type": "function",
        "function": {
            "name": "e2b_run_python",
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
    },
    "data.preview": {
        "type": "function",
        "function": {
            "name": "data_preview",
            "description": "Return a short textual preview (head) of the dataset for grounding.",
            "parameters": {
                "type": "object",
                "properties": {"head": {"type": "integer", "minimum": 1, "maximum": 100}},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    "data.columns": {
        "type": "function",
        "function": {
            "name": "data_columns",
            "description": "Return inferred column names and dtypes from the CSV.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    "viz.save_plot": {
        "type": "function",
        "function": {
            "name": "viz_save_plot",
            "description": "Persist the current matplotlib figure to /artifacts/<fig_name>.png",
            "parameters": {
                "type": "object",
                "properties": {"fig_name": {"type": "string"}},
                "required": ["fig_name"],
                "additionalProperties": False,
            },
        },
    },
}
